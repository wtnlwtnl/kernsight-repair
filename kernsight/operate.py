"""Label-free inference and offline review of a user's paired measurements."""

from __future__ import annotations

import csv
import json
import math
from dataclasses import asdict
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import amtrace, rcaeval, shift
from .contrast import contrast
from .native import DENIED
from .verification import Gate, Pair, check, choose

DEFAULT_GATE = Gate()


def local_model(file):
    if not file:
        raise ValueError("This profile requires --trusted-model trained on your own machine")
    # Pickle inputs may execute code. This path must be enabled explicitly.
    return joblib.load(file)


def ordered(frame, index):
    if index not in frame:
        raise ValueError("Missing time column " + index)
    t = frame[index].to_numpy(float)
    if not len(t) or not np.all(np.isfinite(t)) or (np.diff(t) <= 0).any():
        raise ValueError("Expected finite, strictly increasing timestamps")
    return t


def raw_profile(frame, fields, step=1, warm=36, threshold=3.0):
    """Unfitted robust monitor. Disclose the threshold instead of assigning a confidence."""
    if (
        not fields
        or len(set(fields)) != len(fields)
        or any(f not in frame or f.lower() in DENIED | {"time"} for f in fields)
    ):
        raise ValueError("List only raw numeric telemetry columns, excluding time and all metadata")
    if (
        warm < 6
        or not math.isfinite(threshold)
        or threshold <= 0
        or not math.isfinite(step)
        or step <= 0
    ):
        raise ValueError("Require warm >=6, positive threshold and sample spacing")
    t = ordered(frame, "time")
    parts = np.split(
        np.arange(len(frame)),
        np.flatnonzero(~np.isclose(np.diff(t), step, rtol=1.0e-6, atol=1.0e-9)) + 1,
    )
    samples = 0
    all_values = frame.loc[:, fields].to_numpy(float)
    for ix in parts:
        if len(ix) < warm + 2:
            continue
        values = all_values[ix]
        c = contrast(values, history=warm, horizons=(1, 3, 6), floor=0.02)
        ranks = np.minimum(np.abs(c.persistence[warm:-1]), np.abs(c.persistence[warm + 1 :]))
        # Two valid observations in the same direction, in the same channel.
        ranks = np.where(
            (c.persistence[warm:-1] * c.persistence[warm + 1 :] > 0)
            & np.isfinite(values[warm:-1])
            & np.isfinite(values[warm + 1 :]),
            ranks,
            0.0,
        )
        samples += len(ranks)
        changed = np.flatnonzero(ranks.max(1) > threshold)
        if len(changed):
            j = changed[0]
            row = warm + 1 + j
            order = np.argsort(-ranks[j], kind="stable")[:3]
            items = [
                {
                    "metric": fields[k],
                    "score": float(ranks[j, k]),
                    "direction": "up" if c.persistence[row, k] > 0 else "down",
                    "z": [float(s) for s in c.z[row, k]],
                }
                for k in order
                if ranks[j, k] > 0
            ]
            return {
                "alarm": float(t[ix[row]]),
                "candidates": items,
                "threshold": threshold,
                "replay": "required",
                "status": "investigate",
            }
    return {
        "alarm": None,
        "candidates": [],
        "threshold": threshold,
        "status": "no_alarm" if samples else "insufficient_history",
    }


def host_profile(frame, model, *, all_alarms=False):
    if len(frame) == 0 or frame.node_id.isna().any() or frame.node_id.nunique() != 1:
        raise ValueError("Give one host per AMTrace inference file")
    ts = ordered(frame, "t_window")
    load = local_model(model)
    if isinstance(load, dict):
        detector, ranker, choice, fields = (
            load["fast"],
            load["rank"],
            load["policy"],
            load["features"],
        )
    else:
        detector, ranker, choice, fields = load
    if fields != amtrace.RAW:
        raise ValueError("Model columns do not match this profile")
    raw = frame[fields].to_numpy(np.float32)
    features = np.concatenate(
        [
            amtrace.host_features(raw[ix])
            for ix in np.split(np.arange(len(ts)), np.flatnonzero(np.diff(ts) != 60) + 1)
        ]
    )
    pred = detector.predict_proba(features)[:, 1]
    primary = amtrace.triggers(ts, pred, choice["threshold"], choice["gap"])
    extra = np.empty(0, dtype=int)
    state = None
    if isinstance(load, dict) and load["rule"]:
        from .persistent import Schedule, extra_times

        state = load["state"].predict_proba(features)[:, 1]
        extra = extra_times(ts, state, primary, Schedule(**load["rule"]))
        if "percent" in load:
            from .budget import Allowance

            account = Allowance(np.zeros(len(ts), int), primary)
            extra = account.admit(extra, load["percent"])
    issued = np.sort(np.r_[primary, extra])
    alert_list = []
    if not all_alarms:
        issued = issued[:1]
    extra_set = set(extra)
    for is_extra in (False, True):
        rows = np.array([i for i in issued if (i in extra_set) == is_extra], dtype=int)
        if not len(rows):
            continue
        candidate = ranker
        prob, rule = pred, choice
        if is_extra:
            prob, rule = state, load["rule"]
            if load.get("extra_rank", "active") == "active":
                candidate = load["active_rank"]
        scores = candidate.predict_proba(features[rows])
        for i, weights in zip(rows, scores, strict=True):
            alert_list.append(
                {
                    "status": "investigate",
                    "alarm": float(ts[i]),
                    "evidence": "persistent" if is_extra else "onset",
                    "score": float(prob[i]),
                    "threshold": float(rule["threshold"]),
                    "replay": "required",
                    "candidates": [
                        {"metric": str(candidate.classes_[k]), "score": float(weights[k])}
                        for k in np.argsort(-weights)[:3]
                    ],
                }
            )
    alert_list.sort(key=lambda record: record["alarm"])
    first = alert_list[0] if alert_list else {"status": "no_alarm", "alarm": None, "candidates": []}
    if all_alarms:
        return {
            **first,
            "notifications": alert_list,
            "primary_count": len(primary),
            "extra_count": len(extra),
        }
    return first


def services_profile(frame, model, method="relative"):
    ordered(frame, "time")
    fitted, thresholds = local_model(model)
    if method not in shift.VIEWS or set(fitted) != set(shift.VIEWS):
        raise ValueError("Use a trusted local shift --save-models output")
    if any(k not in ("time",) and ("_" not in k or k.lower() in DENIED) for k in frame):
        raise ValueError("Only time and service_metric columns expected")
    st = shift.scaled(rcaeval.transform(frame))
    s = shift.infer(st, {method: fitted[method]})[method]
    i = rcaeval.first_alarm(s, thresholds[method])
    if i is None:
        return {
            "status": "no_alarm" if len(st.times) >= rcaeval.WARM + 2 else "insufficient_history",
            "alarm": None,
            "candidates": [],
        }
    return {
        "status": "investigate",
        "alarm": float(st.times[i]),
        "method": method,
        "threshold": float(thresholds[method]),
        "replay": "required",
        "candidates": [
            {"service": st.services[k], "score": float(s[i, k])} for k in np.argsort(-s[i])[:3]
        ],
    }


def diagnose(args):
    if args.profile == "amtrace":
        frame = pd.read_csv(args.csv, usecols=amtrace.ID + amtrace.RAW, dtype={"node_id": str})
        result = host_profile(frame, args.trusted_model, all_alarms=args.all_alarms)
    else:
        frame = pd.read_csv(args.csv)
        if args.profile == "services":
            result = services_profile(frame, args.trusted_model, args.method)
        else:
            fields = [c.strip() for c in (args.fields or "").split(",") if c.strip()]
            result = raw_profile(frame, fields, args.step, args.warm, args.threshold)
    return {"profile": args.profile, "changed_system": False, **result}


def boolean(text):
    if text not in ("0", "1"):
        raise ValueError("CSV flags must be 0 or 1")
    return text == "1"


def review(file: Path, limit_ns, gate=DEFAULT_GATE):
    """Require ordered probe evidence. A retained outcome needs a second complete batch."""
    trials = {}
    order = []
    with file.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        names = {
            "proposal",
            "phase",
            "control_ns",
            "edited_ns",
            "same_result",
            "edited_first",
            "request_id",
        }
        if (
            not reader.fieldnames
            or len(reader.fieldnames) != len(names)
            or set(reader.fieldnames) != names
        ):
            raise ValueError("Unexpected input columns. See docs/operations.md")
        seen = set()
        identifiers = {"probe": set(), "audit": set()}
        for row in reader:
            action = row["proposal"]
            phase = row["phase"]
            key = (action, row["request_id"])
            if not action or phase not in ("probe", "audit") or key in seen or not key[1]:
                raise ValueError("Missing or repeated input ID for a proposal, or bad phase")
            if action not in order:
                if phase != "probe":
                    raise ValueError("Audit cannot create a proposal")
                order.append(action)
            seen.add(key)
            identifiers[phase].add(row["request_id"])
            pair = Pair(
                int(row["control_ns"]),
                int(row["edited_ns"]),
                boolean(row["same_result"]),
                boolean(row["edited_first"]),
            )
            trials.setdefault((action, phase), []).append(pair)
    if identifiers["probe"] & identifiers["audit"]:
        raise ValueError("Audit inputs must be disjoint from all probes")
    if not 1 <= len(order) <= gate.budget:
        raise ValueError("Outside proposal budget")
    if not math.isfinite(limit_ns) or limit_ns <= 0:
        raise ValueError("Invalid healthy limit")
    scores = {key: check(pairs, limit_ns, gate) for key, pairs in trials.items()}
    selected = choose("verified", [scores[a, "probe"] for a in order], gate)
    name = order[selected] if selected is not None else None
    audit = scores.get((name, "audit"))
    state = (
        "abstain"
        if name is None
        else (
            "independent_audit_required"
            if audit is None
            else ("confirmed" if audit.accepted else "rollback")
        )
    )
    return {
        "changed_system": False,
        "order_warning": any(len({p.edited_first for p in batch}) < 2 for batch in trials.values()),
        "decision": state,
        "proposal": name,
        "limit_ns": limit_ns,
        "gate": asdict(gate),
        "evidence": [
            {
                "proposal": k[0],
                "phase": k[1],
                "reason": v.reason,
                "accepted": v.accepted,
                **asdict(v),
            }
            for k, v in scores.items()
        ],
    }


def emit(result, out):
    doc = json.dumps(result, indent=2, allow_nan=False, ensure_ascii=False)
    if out is not None:
        out.parent.mkdir(exist_ok=True, parents=True)
        out.write_text(doc + "\n", encoding="utf8")
    print(doc)
