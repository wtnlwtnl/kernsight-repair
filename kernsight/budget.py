"""A host-level prefix constraint on extra AMTrace incident alarms."""

from __future__ import annotations

import itertools
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import amtrace as am
from .metrics import first_hits
from .persistent import Schedule, diagnostics, extra_times, predict_rank

CAPS = (5, 10, 20)


class Allowance:
    """A causal budget. Host identifiers group contiguous records, never enter a model."""

    def __init__(self, hosts, primary):
        self.host = np.asarray(hosts)
        self.primary = np.asarray(primary, dtype=np.int64)
        if (
            self.host.ndim != 1
            or not len(self.host)
            or self.host[0] != 0
            or self.host.dtype.kind not in "iu"
            or not np.isin(np.diff(self.host), [0, 1]).all()
            or self.primary.ndim != 1
            or (np.diff(self.primary) <= 0).any()
            or (self.primary < 0).any()
            or (self.primary >= len(self.host)).any()
        ):
            raise ValueError("Provide contiguous host codes and increasing primary indices")
        self.start = np.r_[0, np.flatnonzero(np.diff(self.host)) + 1]
        self.previous = np.searchsorted(self.primary, self.start)

    def admit(self, secondary, percent):
        """Issue at most floor(percent * primary_so_far / 100) per host at every step."""
        q = np.asarray(secondary, dtype=np.int64)
        if (
            type(percent) is not int
            or not 0 <= percent <= 100
            or q.ndim != 1
            or (np.diff(q) <= 0).any()
            or (q < 0).any()
            or (q >= len(self.host)).any()
        ):
            raise ValueError("Bad extra alarm sequence or percentage")
        if not len(q):
            return q
        count = np.searchsorted(self.primary, q)
        if (count != np.searchsorted(self.primary, q, side="right")).any():
            raise ValueError("The onset detector has priority at a simultaneous alarm")
        h = self.host[q]
        credits = (count - self.previous[h]) * percent // 100
        # The next alarm spends one available credit or is discarded. Evaluated
        # per host as a prefix minimum of the earned-minus-requested trajectory.
        # u_j = min(u_(j-1)+1, c_j), with u_0 = 0 and c_j nondecreasing.
        bounds = np.r_[0, np.flatnonzero(np.diff(h)) + 1, len(h)]
        keep = np.empty(len(q), bool)
        for a, b in itertools.pairwise(bounds):
            index = np.arange(1, b - a + 1)
            charged = index + np.minimum.accumulate(np.minimum(credits[a:b] - index, 0))
            keep[a:b] = np.diff(charged, prepend=0) > 0
        return q[keep]

    def evidence(self, kept, percent):
        joined = np.sort(np.r_[self.primary, kept])
        return pd.DataFrame(
            {
                "host": self.host[joined],
                "secondary": np.isin(joined, kept),
                "percent": percent,
            }
        )


@dataclass
class Prediction:
    key: np.ndarray
    credit: Allowance
    score: np.ndarray
    onset: np.ndarray
    state: np.ndarray


def forecast(clock, split, x, models):
    rows = clock.rows.split.to_numpy() == split
    key = clock.key[rows]
    data = x[rows]
    host = pd.factorize(clock.rows.node_id[rows])[0]
    fast = am.triggers(
        key,
        models["fast"].predict_proba(data)[:, 1],
        models["policy"]["threshold"],
        models["policy"]["gap"],
    )
    return Prediction(
        key,
        Allowance(host, fast),
        models["state"].predict_proba(data)[:, 1],
        predict_rank(models["rank"], data),
        predict_rank(models["active_rank"], data),
    )


def configure(clock, p):
    events = clock.events.split.to_numpy() == "val"
    start, end = clock.begin[events], clock.end[events]
    roots = clock.events.root_metric.to_numpy()[events]
    primary = p.credit.primary

    def score(issued):
        i, j = first_hits(start, end, p.key[issued])
        match = issued[j]
        same = p.onset[match, 0]
        mixed = np.where(np.isin(match, primary), same, p.state[match, 0])
        n = int((same == roots[i]).sum())
        active = int((mixed == roots[i]).sum())
        return (
            max(n, active),
            2 * len(i) / (len(issued) + len(start)),
            -len(issued),
            int(n >= active),
        )

    baseline = score(primary)
    best = {cap: (baseline + (float("inf"), 0, 0), None) for cap in CAPS}
    for t in np.unique(np.quantile(p.score, np.linspace(0.65, 0.999, 65))):
        for w in (2, 3, 6):
            for gap in (0, 2, 6, 15):
                rule = Schedule(float(t), w, gap)
                candidate = extra_times(p.key, p.score, primary, rule)
                if not len(candidate):
                    continue
                for cap in CAPS:
                    kept = p.credit.admit(candidate, cap)
                    if not len(kept):
                        continue
                    s = score(np.sort(np.r_[primary, kept])) + (float(t), w, gap)
                    if s[1] >= baseline[1] and s > best[cap][0]:
                        best[cap] = (s, rule)
    return {
        str(c): {
            "n": len(start),
            "correct": v[0],
            "f1": v[1],
            "alarms": -v[2],
            "active_rank": not bool(v[3]),
            "rule": asdict(r) if r else None,
        }
        for c, (v, r) in best.items()
    }


def notify(p, choice, cap):
    rule = choice["rule"]
    extra = extra_times(p.key, p.score, p.credit.primary, Schedule(**rule) if rule else None)
    granted = p.credit.admit(extra, cap)
    selectors = np.sort(np.r_[p.credit.primary, granted])
    ranks = p.onset[selectors].copy()
    if choice["active_rank"]:
        ranks[np.isin(selectors, granted)] = p.state[granted]
    return selectors, ranks, p.credit.evidence(granted, cap)


def ledger_stats(log):
    required = ["base", "clip", "5", "10", "20"]
    if set(log.method) != set(required) or log.empty or not log.secondary.isin([True, False]).all():
        raise ValueError("Incomplete per-host alarm sequence")
    sizes = log.loc[~log.secondary].groupby(["host", "method"]).size().unstack()
    if sizes.isna().any().any() or not sizes.nunique(axis=1).eq(1).all():
        raise ValueError("Primary alarm counts changed")
    stats = {}
    for name in required:
        t = log.loc[log.method == name].reset_index(drop=True)
        pct = {"base": 0, "clip": 10}.get(name)
        if pct is None:
            pct = int(name)
        added = t.secondary.groupby(t.host).cumsum()
        paid = (~t.secondary).groupby(t.host).cumsum()
        if (
            not t.host.is_monotonic_increasing
            or not t.percent.eq(pct).all()
            or (added * 100 > paid * pct).any()
        ):
            raise ValueError("An alarm prefix exceeds its allowance")
        total = t.groupby("host").secondary.agg(["size", "sum"])
        earned = ((total["size"] - total["sum"]) * pct // 100).sum()
        stats[name] = {
            "primary": int((~t.secondary).sum()),
            "added": int(t.secondary.sum()),
            "earned": int(earned),
            "hosts_adding": int((total["sum"] > 0).sum()),
        }
    return stats


def run(path: Path, out: Path, model_path: Path, save_models=False):
    out.mkdir(parents=True, exist_ok=True)
    model = joblib.load(model_path)
    if not isinstance(model, dict) or model["features"] != am.RAW or "percent" in model:
        raise ValueError("Use your trusted output from persistent --save-models")
    clock = am.load(path)
    x = am.build_features(clock)
    print("Choosing rules on validation only", flush=True)
    config = configure(clock, forecast(clock, "val", x, model))
    print("Frozen", config, flush=True)
    p = forecast(clock, "test", x, model)
    idx = np.flatnonzero(clock.rows.split.to_numpy() == "test")
    strategies = {
        "base": ({"rule": None, "active_rank": False}, 0),
        "clip": ({"rule": model["rule"], "active_rank": True}, 10),
        **{str(c): (config[str(c)], c) for c in CAPS},
    }
    methods = {}
    detail = {}
    logs = []
    observations = []
    for name, (rule, cap) in strategies.items():
        indices, rank, issued = notify(p, rule, cap)
        methods[name], rows = am.score(clock, idx[indices], rank)
        issued["method"] = name
        logs.append(issued)
        if name == "base":
            base = rows
            duration = pd.cut(
                1 + (rows[am.END] - rows[am.START]) // 60,
                [0, 1, 5, 15, np.inf],
                labels=["one", "2-5", "6-15", "16+"],
            )
        detail[name] = diagnostics(rows, base, rows.node_id, duration)
        clean = rows[["detected", "delay", "right1", "right3"]].copy()
        clean["event"] = np.arange(len(rows))
        clean["host"] = pd.factorize(rows.node_id)[0]
        clean["method"] = name
        observations.append(clean)
    if save_models:
        params = config["10"]
        joblib.dump(
            {
                **model,
                "rule": params["rule"],
                "percent": 10,
                "extra_rank": "active" if params["active_rank"] else "onset",
            },
            out / "budget.joblib",
        )
    ledger = pd.concat(logs, ignore_index=True)
    doc = {"validation": config, "methods": methods, "detail": detail, "cost": ledger_stats(ledger)}
    for name, t in [
        ("budget", pd.concat(observations, ignore_index=True)),
        ("budget-alarms", ledger),
    ]:
        t.to_csv(out / (name + ".csv.gz"), index=False, compression={"method": "gzip", "mtime": 0})
    (out / "budget.json").write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n")
    print(pd.DataFrame(methods).T[["alarms", "matched", "yield1", "yield3", "f1"]].round(5))
