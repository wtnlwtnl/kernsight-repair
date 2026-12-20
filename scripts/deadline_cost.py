"""Measure the conditional schedule on fixed responses. Keep the full-cost backup separate."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

import deadline_study as ds
import engine_trial as et
import policy_study as common

from kernsight import backup
from kernsight import deadline_trial as sparse
from kernsight import deadlines as dd

SOURCES = ds.SIZES | {"engine": et.COUNT}


def compare(c, prior):
    result = {"group": c.group, "index": c.spec["index"], "active": c.active}
    if c.active != prior["active"] or result["index"] != prior["index"]:
        raise ValueError("Mismatched observation")
    if not c.active:
        return result
    plan = dd.plan(c.rows[:3], c.target, c.rank)
    if (plan.rule.default if plan else 0) != prior.get("mask", 0):
        raise ValueError("Pilot changed")
    if not plan:
        return {**result, "screen": prior["cost"]}
    fresh = [q.restrict(plan.arms) for q in c.fresh(plan.design.n)]
    dense = plan.confirm(fresh, c.guard)
    if dense.level != prior["level"] or dense.cost != prior["cost"]:
        raise ValueError("Different original verdict")
    conditional = sparse.Trial(plan)
    anchor = sparse.Trial(plan, anchor_only=True)
    sizes = []
    for row in fresh:
        if not conditional.needed:
            break
        if not anchor.needed or not set(anchor.needed) <= set(conditional.needed):
            raise ValueError("Hidden evidence is needed at the anchor")
        sizes.append([len(anchor.needed), len(conditional.needed)])
        for trial in (anchor, conditional):
            trial.add(row.restrict(trial.needed))
    actual = conditional.result(c.guard)
    point = anchor.result(c.guard)
    limit = (plan.design.n - plan.design.k) * (len(plan.arms) - 2)
    if (
        actual.level != dense.level
        or point.level != min(dense.level, 0)
        or actual.cost > dense.cost
        or not 0 <= actual.cost - point.cost <= limit
        or anchor.tokens != conditional.tokens
    ):
        raise ValueError("Incorrect level or budget bound")
    secondary = backup.decide(plan, fresh, c.guard)
    if secondary.report.level < actual.level:
        raise ValueError("Backup withdrew an answer")
    plain = plan.confirm(fresh, dict.fromkeys(plan.arms, True)).level
    use_same = plain == 0 and plan.rule.cases and prior["constant"] >= 1
    if secondary.report.level >= 1 and secondary.secondary and not use_same:
        raise ValueError("Stricter test can only reduce unadjusted extensions")
    extra = actual.cost - point.cost
    return {
        **result,
        "proposal": plan.rule.default,
        "full": dense.cost,
        "conditional": actual.cost,
        "anchor": point.cost,
        "sizes": sizes,
        "early": len(sizes) < plan.design.n,
        "extra": extra,
        "limit": limit,
        "default": actual.level,
        "raw": plain,
        "opportunity": plain == 0 and bool(plan.rule.cases),
        "added": secondary.secondary,
        "backup": secondary.report.level,
        "uncorrected": prior["constant"] if use_same else actual.level,
        "k_prime": secondary.cutoff,
        "held": prior["held_level"],
        "held_constant": prior["held_constant"],
    }


def total(rows):
    selected = [r for r in rows if "proposal" in r]

    def costs(key):
        return sum(r.get(key, r.get("screen", 0)) for r in rows)

    cases = Counter(str(r["extra"]) for r in selected)
    compare = {}
    for name in ("default", "backup", "uncorrected"):
        out = Counter()
        for r in selected:
            returned = r[name]
            fallback = r["default"] == 0 and returned >= 1
            held = r["held_constant"] if fallback else r["held"]
            out["complete"] += returned >= 1
            out["supported"] += returned >= 1 and held >= 1
            out["added"] += int(fallback)
            out["added_supported"] += fallback and held >= 1
            out["exact"] += returned >= 1 and held >= returned
            out["five"] += returned >= 501
            out["supported_five"] += returned >= 501 and held >= 501
        compare[name] = dict(out)
    return {
        "n": len(rows),
        "active": sum(r["active"] for r in rows),
        "selected": len(selected),
        "early_stop": sum(r["early"] for r in selected),
        "anchor": costs("anchor"),
        "conditional": costs("conditional"),
        "full": costs("full"),
        "extra": costs("conditional") - costs("anchor"),
        "paying": sum(r["extra"] > 0 for r in selected),
        "sharp": sum(0 < r["extra"] == r["limit"] for r in selected),
        "extra_histogram": dict(cases),
        "timing_failure": sum(r["raw"] < 0 for r in selected),
        "anchor_veto": sum(r["default"] < 0 <= r["raw"] for r in selected),
        "backup_eligible": sum(r["opportunity"] for r in selected),
        "backup_timing": sum(r["added"] for r in selected),
        "verdicts": compare,
    }


def analyze(root, source):
    f = root / ("engine/decisions.json.gz" if source == "engine" else f"deadlines/{source}.json.gz")
    with gzip.open(f, "rt") as archive:
        prior = {r["index"]: r for r in json.load(archive)}
    rows = [compare(c, prior[c.spec["index"]]) for c in common.recordings(root, source)]
    if (
        len(prior) != SOURCES[source]
        or len(rows) != len(prior)
        or {r["index"] for r in rows} != set(prior)
    ):
        raise ValueError("Incomplete decision sequence")
    doc = {
        gr: total([r for r in rows if r["group"] == gr])
        for gr in sorted({c["group"] for c in rows})
    }
    if source == "catalog":
        doc["standard"] = total([r for r in rows if r["group"] != "sham"])
    return doc, rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/deadline-cost"))
    cli.add_argument("--source", choices=SOURCES, required=True)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    doc, rows = analyze(args.root, args.source)
    common.archive(args, doc, rows)
    print(args.source, doc["primary" if args.source == "engine" else "standard"])


if __name__ == "__main__":
    main()
