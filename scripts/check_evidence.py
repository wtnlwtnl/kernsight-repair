"""Audit repair decisions directly from the measured traces, without timing reruns."""

from __future__ import annotations

import argparse
import gzip
import json
import statistics as stats
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd
from replay_functions import summarize

from kernsight.metrics import paired_bootstrap
from kernsight.replay import SCENARIOS, monitor, propose
from kernsight.verification import POLICIES, Gate, Pair, check, choose, screen
from kernsight.workload import PREVIOUS, RELEASE, Measurement, patch, rollback_edit

ROOT = Path(__file__).resolve().parents[1]
KNOWN = {s.name: s for s in SCENARIOS}
OTHER = ("median-pairs", "median-arms", "before-after", "only-gain")
GATE = Gate()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def lines(folder, name):
    raw = folder / name
    if raw.exists():
        with raw.open(encoding="utf8") as f:
            yield from (json.loads(line) for line in f)
    else:
        with gzip.open(folder / (name + ".gz"), "rt", encoding="utf8") as f:
            yield from (json.loads(line) for line in f)


def check_functions(folder):
    paper = json.loads((folder / "functions.json").read_text())
    cases = list(lines(folder, "functions.jsonl"))
    ids = set()
    for r in cases:
        key = (r["case"], r["repeat"])
        require(key not in ids, "Duplicate case")
        ids.add(key)
        require(r["limit_ns"] == 1.5 * stats.median(r["ref_ns"]), "Unexpected control cap")
        for phase in ("decision", "audit", "sham"):
            row = r[phase]
            ev = check(
                [Pair(**{k: v for k, v in p.items() if k != "seed"}) for p in row["pairs"]],
                r["limit_ns"],
                GATE,
            )
            require(
                asdict(ev) == row["evidence"] and ev.accepted == row["accepted"],
                f"Function mismatch {key}/{phase}",
            )
    require(paper["patches"] == summarize(cases), "Function totals disagree")
    return {
        "repetitions": len(cases),
        "changes": len(paper["patches"]),
        **{
            col: sum(c[col] for c in paper["patches"].values())
            for col in ("accepted", "confirmed", "audit", "sham", "mismatches")
        },
    }


def more_policies(name, scores, baseline):
    for j, e in enumerate(scores):
        if name == "only-gain" and e.improvement and e.valid:
            return j
        if not (e.valid and e.healthy):
            continue
        if name == "median-pairs" and e.median_gain > GATE.gain:
            return j
        if name == "median-arms" and e.median_edited_ns < (1 - GATE.gain) * e.median_control_ns:
            return j
        if name == "before-after" and e.median_edited_ns < (1 - GATE.gain) * baseline:
            return j
    return None


def verify(r):
    sc = KNOWN[r["scenario"]]
    measurements = [Measurement(**m) for m in r["trace"]]
    a, stages, limit = monitor(measurements)
    require(
        a == r["alarm"] and stages == r["stages"] and np.isclose(limit, r["limit_ns"]),
        "Alarm mismatch",
    )
    early = a is not None and a < r["change"]
    current = PREVIOUS if early else RELEASE
    probes = r["probes"]
    actions = propose(stages, current, PREVIOUS)
    require(actions == [p["action"] for p in probes], "Mismatched candidate list")
    evals = []
    audits = []
    costs = []
    for p in probes:
        for label, field, records in (
            ("probe", "pairs", evals),
            ("audit", "holdout_pairs", audits),
        ):
            pairs = [Pair(**q) for q in p[field]]
            ev = check(pairs, limit)
            require(asdict(ev) == p[label], "Inconsistent treatment evidence")
            records.append(ev)
            short = screen(iter(pairs), limit)
            require(short.accepted == ev.accepted, "Disagreement after pruning")
            if label == "probe":
                raw = [x.edited_ns + x.control_ns for x in pairs]
                costs.append((short.count, sum(raw[: short.count]), sum(raw)))
    selected = {name: choose(name, evals) for name in POLICIES}
    require(selected == r["decisions"], "Decision mismatch")
    i = selected["verified"]
    status = "abstain" if i is None else ("kept" if audits[i].accepted else "rolled_back")
    after = rollback_edit(current, actions[i]) if status == "kept" else current
    require(
        status == r["status"] and patch(current, after) == r["patch"], "Rollback state mismatch"
    )
    baseline = stats.median(m.elapsed for m in measurements[-2:])
    selected.update({k: more_policies(k, evals, baseline) for k in OTHER})
    for name, j in selected.items():
        edited = j is not None
        ok = bool(edited and audits[j].accepted and actions[j] in sc.targets)
        used = (
            0
            if name == "blind"
            else 1
            if name == "top1" and actions
            else j + 1
            if edited
            else len(actions)
        )
        yield {
            "seed": r["seed"],
            "scenario": sc.name,
            "policy": name,
            "kind": sc.kind,
            "applied": edited,
            "action": actions[j] if edited else None,
            "hit": sc.repairable
            and a is not None
            and not early
            and stages[0] == sc.targets[0].split(".")[0],
            "timely": a is not None and not early,
            "early": early,
            "status": status,
            "success": ok,
            "unverified": edited and not ok,
            "semantic": edited and not audits[j].valid,
            "lost_timing": edited and audits[j].valid and not audits[j].accepted,
            "audit_pass": edited and audits[j].accepted,
            "holdout_gain": audits[j].median_gain if ok else None,
            "probe_ms": sum(r["probe_ms"][:used]),
            "pairs": GATE.samples * used,
            "short_pairs": sum(c[0] for c in costs[:used]),
            "short_ns": sum(c[1] for c in costs[:used]),
            "full_ns": sum(c[2] for c in costs[:used]),
            "monitor_ms": r["decision_ms"],
            "sequence": tuple(actions),
        }


def episode_data(folder):
    base = pd.read_csv(folder / "trials.csv").set_index(["seed", "scenario", "policy"])
    records = pd.DataFrame(row for r in lines(folder, "traces.jsonl") for row in verify(r))
    merged = (
        records[records.policy.isin(POLICIES)]
        .set_index(["seed", "scenario", "policy"])
        .sort_index()
    )
    require(base.index.is_unique and merged.index.equals(base.sort_index().index), "Lost rows")
    for k in ("applied", "success", "pairs", "audit_pass", "early", "action"):
        require(
            merged[k].fillna("-").equals(base.sort_index()[k].fillna("-")),
            f"Inconsistent outcomes for {k}",
        )
    return records


def aggregate(t):
    all_methods = {}
    for name, x in t.groupby("policy"):
        a = x[x.pairs > 0]
        pos = x[x.kind == "single"]
        all_methods[name] = {
            "applied": int(x.applied.sum()),
            "success": int(x.success.sum()),
            "commits_on_controls": int(x.loc[x.kind != "single", "applied"].sum()),
            "wrong_or_unverified": int(x.unverified.sum()),
            "audit_output_mismatch": int(x.semantic.sum()),
            "audit_timing_failure": int(x.lost_timing.sum()),
            "audit_pass": int(x.audit_pass.sum()),
            "single_yield": float(pos.success.mean()),
            "median_holdout_gain_success": float(x.holdout_gain.median())
            if x.success.any()
            else None,
            "median_probe_ms": float(a.probe_ms.median()) if len(a) else None,
            "p95_probe_ms": float(a.probe_ms.quantile(0.95)) if len(a) else None,
            "pairs": int(x.pairs.sum()),
        }
    v = t[t.policy == "verified"]
    single = v[v.kind == "single"]
    a = v[v.pairs > 0]
    by_scenario = {}
    for k, g in v.groupby("scenario"):
        by_scenario[k] = {
            "total": len(g),
            "timely": int(g.timely.sum()),
            "early": int(g.early.sum()),
            "commit": int(g.applied.sum()),
            "retain": int(g.audit_pass.sum()),
            "correct": int(g.success.sum()),
            "rollback": int((g.status == "rolled_back").sum()),
            "applied_by": t[t.scenario == k].groupby("policy").applied.sum().to_dict(),
        }
    delta = {}
    for col in ("success", "unverified"):
        sub = t.query("kind=='single'") if col == "success" else t
        values = sub.pivot(index=["scenario", "seed"], columns="policy", values=col)
        delta[col] = {
            name: paired_bootstrap(
                values.verified, values[name], values.index.get_level_values("scenario")
            )
            for name in (*POLICIES, *OTHER)
            if name != "verified"
        }
    return {
        "episodes": len(v),
        "single": len(single),
        "timely_single": int(single.timely.sum()),
        "stage_hit_single": int(single.hit.sum()),
        "early": int(v.early.sum()),
        "early_single": int(single.early.sum()),
        "monitor_ms_median": float(v.monitor_ms.median()),
        "status": dict(Counter(v.status)),
        "policy": all_methods,
        "by_scenario": by_scenario,
        "delta": delta,
        "pruning": {
            "alarms_with_probes": len(a),
            "full_pairs": int(a.pairs.sum()),
            "short_pairs": int(a.short_pairs.sum()),
            "full_exec_ms": float(a.full_ns.sum() / 1e6),
            "short_exec_ms": float(a.short_ns.sum() / 1e6),
            "saved_fraction": float(1 - a.short_ns.sum() / a.full_ns.sum()),
            "shorter_episodes": int((a.short_pairs < a.pairs).sum()),
        },
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, default=ROOT / "results")
    cli.add_argument(
        "--write", action="store_true", help="Rebuild the aggregate file from verified inputs"
    )
    args = cli.parse_args()
    root = args.results
    frames = [episode_data(root / f"replay-{i}") for i in (1, 2)]
    res = aggregate(pd.concat(frames))
    res["functions"] = check_functions(root / "functions")
    file = root / "combined.json"
    if args.write:
        file.write_text(json.dumps(res, indent=2, sort_keys=True, allow_nan=False) + "\n")
    else:
        require(
            json.loads(file.read_text()) == res, "Aggregate differs from the archived measurements"
        )
    print(
        "Verified",
        res["episodes"],
        "deployment traces and",
        res["functions"]["repetitions"],
        "function screening runs.",
    )
    print(res["pruning"])
    print(
        pd.DataFrame(res["policy"])
        .T[["applied", "audit_output_mismatch", "success", "wrong_or_unverified", "pairs"]]
        .to_string()
    )


if __name__ == "__main__":
    main()
