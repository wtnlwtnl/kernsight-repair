"""Replay larger rollback families on complete tables. No new executions or imputed edits."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

import imaging_trial as images
import policy_study as pc

from kernsight import deadlines, policy_controls
from kernsight import necessity as ns

SIZES = {"discovery": 560, "paths": 1152, "imaging": 360}


def records(root, source):
    if source != "imaging":
        yield from pc.recordings(root, source)
        return
    for spec, (chart, rows, held, guard, _, _) in images.stream(root / "imaging"):
        t = chart.first("combined", "contract", 1)
        active = t is not None and t >= spec["change"]
        yield pc.Case(
            spec,
            spec["mode"] + "_" + spec["group"],
            active,
            tuple(map(float, 1.5 * chart.expected[0])),
            chart.rank(t) if active else (),
            rows,
            guard,
            held,
        )


def evaluate(c, plan, rows, k):
    """The compact checker and an independent table must give identical decisions."""
    arms = plan.arms[1:]
    target = plan.target
    rule = plan.policy
    choices = [rule.choose(j) for j in range(rule.all + 1)]
    fixed = [rule.default] * len(choices)
    tally = policy_controls.Counts(rows, target, arms)
    table = {a: ns.votes(rows, target, a) for a in arms}
    failure = ns.violation(rule, table, k, k, c.guard)
    anchor = ns.violation(rule, table, k, k, c.guard, anchor_only=True)
    raw_constant = ns.Policy(rule.width, rule.default, ())
    constant = ns.violation(raw_constant, table, k, k, c.guard)
    direct = (
        c.guard[rule.default] and tally.passes(rule.default, rule.all, k),
        tally.confirms(choices, k, c.guard),
        tally.confirms(fixed, k, c.guard),
    )
    observed = (anchor is None, failure is None, constant is None)
    if direct != observed:
        raise ValueError("Compressed and enumerated verdicts disagree")
    if observed[1] and not observed[0]:
        raise ValueError("A complete policy cannot repair an invalid anchor")
    proof = {}
    if failure is None and rule.default.bit_count() == 3:
        for mask in rule.forces():
            witnesses = ns.pivotal(rule, table, k, k, mask)
            if len(witnesses) > 6 * ns.per_alternative(len(rows), k, k):
                raise ValueError("Too many pivotal deadlines")
            proof[str(mask)] = [[i, a, list(v)] for i, (a, v) in witnesses.items()]
    return {
        "n": len(rows),
        "k": k,
        "pass": dict(zip(("anchor", "complete", "constant"), observed, strict=True)),
        "failure": list(failure) if failure is not None else None,
        "pivotal": proof,
    }


def compare(c):
    obs = {"index": c.spec["index"], "group": c.group, "active": c.active}
    if not c.active:
        return obs
    screen = c.rows[:3]
    plans = {str(b): ns.plan(screen, c.target, c.rank, triple_budget=b) for b in (80, 128)}
    original = deadlines.plan(screen, c.target, c.rank)
    plan = plans["80"]
    if plan is None:
        if original or plans["128"]:
            raise ValueError("Missing proposal")
        return obs
    rule = plan.policy
    size = rule.default.bit_count()
    if (size < 3) != bool(original):
        raise ValueError("New proposal changed action priority")
    if original and (
        original.rule.default != rule.default
        or original.design != plan.design
        or any(original.rule.lookup(j) != rule.choose(j) for j in range(rule.all + 1))
    ):
        raise ValueError("Unexpected difference in the paired proposal")
    obs.update(
        {
            "arm": rule.default,
            "size": size,
            "labels": [list(v) for v in rule.labels],
            "forces": list(rule.forces()),
            "held": evaluate(c, plan, c.held, len(c.held) // 2 + 1),
        }
    )
    for name, trial in plans.items():
        if trial.policy != rule:
            raise ValueError("The cost cap cannot change the proposal")
        fresh = c.fresh(trial.design.n)
        result = evaluate(c, trial, fresh, trial.design.k)
        final = trial.confirm(fresh, c.guard)
        for j in range(rule.all + 1):
            key = "anchor" if j == rule.all else "complete"
            if final.recommend(j) != (rule.choose(j) if result["pass"][key] else 0):
                raise ValueError("Wrong policy output")
        if original:
            old = original.confirm(fresh, c.guard)
            if (
                (old.level >= 0) != result["pass"]["anchor"]
                or (old.level >= 1) != result["pass"]["complete"]
                or original.cost + 3 != final.cost
            ):
                raise ValueError("Prior decisions changed")
        obs[name] = {**result, "cost": final.cost}
    return obs


def report(rows, budget):
    counts = Counter(n=len(rows))
    for row in rows:
        if not row["active"]:
            continue
        counts["timely"] += 1
        counts["extra_cost"] += 3
        size = row.get("size")
        if size is None:
            continue
        suffix = "triple" if size == 3 else "prior"
        test = row[budget]
        counts[suffix] += 1
        if size == 3:
            counts["extra_cost"] += test["cost"] - 24
            if test["pass"]["complete"]:
                lengths = [m.bit_count() for m in row["forces"]]
                counts[f"forces_{min(lengths)}_{max(lengths)}"] += 1
        for key, yes in test["pass"].items():
            counts[f"{suffix}_{key}"] += yes
            counts[f"{suffix}_{key}_supported"] += yes and row["held"]["pass"][key]
    return dict(counts)


def run(root, source, out, verify):
    rows = [compare(c) for c in records(root, source)]
    if len(rows) != SIZES[source]:
        raise ValueError("Wrong cohort size")
    if len({(r["index"], r["group"]) for r in rows}) != len(rows):
        raise ValueError("Repeated case")
    groups = sorted({r["group"] for r in rows})
    result = {
        k: {b: report([r for r in rows if r["group"] == k], b) for b in ("80", "128")}
        for k in groups
    }
    summary = out / f"{source}.json"
    detail = summary.with_suffix(".json.gz")
    if verify:
        with gzip.open(detail, "rt") as f:
            if rows != json.load(f) or result != json.loads(summary.read_text()):
                raise ValueError("Larger rollback replay differs")
    else:
        out.mkdir(exist_ok=True, parents=True)
        summary.write_text(json.dumps(result, indent=2) + "\n")
        with gzip.GzipFile(filename=detail, mode="wb", mtime=0) as f:
            f.write(json.dumps(rows, separators=(",", ":"), allow_nan=False).encode())
    for name, entry in result.items():
        print(
            name,
            entry["80"].get("triple", 0),
            [
                (
                    x.get("triple_complete", 0),
                    x.get("triple_complete_supported", 0),
                    x.get("extra_cost", 0),
                )
                for x in entry.values()
            ],
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/wide"))
    cli.add_argument("--source", choices=tuple(SIZES), required=True)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    run(args.root, args.source, args.out, args.verify)
