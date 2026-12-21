"""Compare all-but-one removal forecasts with recorded common-parent singleton measurements."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import mean

from projections import cap, evaluate
from records import ARCHIVE, ROOT, Reader, check
from score import write

FORECASTS = ("subtract", "sparse", "parent", "whole")


def threshold(obs, floor):
    return max(cap(obs.a, obs.barrier), (floor * obs.a - 1) // 10000)


def corrected(n, size, available):
    check(n >= 2 and 1 <= size <= n, "invalid removal size")
    return size if size < n - 1 else n - int(available)


def fit_others(key, i, whole, observations):
    """Displacement in instructions, computed without the withheld comparison."""
    values = [v[key] for j, v in enumerate(observations) if i != j]
    y = whole[key].b - whole[key].a
    return dict(
        subtract=y - sum(v.b - v.a for v in values),
        sparse=y - sum(v.b - v.a for v in values if v.relevant),
        parent=0,
        whole=y,
    )


def event(e, keys, scope, floor=0):
    n = len(e.meta)
    check(len(e.common(keys)) == len(keys) and n >= 2, "complete subsets")
    limits = {k: threshold(e.whole[k], floor) for k in keys}
    residual = {k: e.whole[k].b - e.whole[k].a - sum(v[k].b - v[k].a for v in e.data) for k in keys}
    table = []
    for i, m in enumerate(e.meta):
        flags = set()
        predictions = {label: set() for label in FORECASTS}
        for k in keys:
            hat = fit_others(k, i, e.whole, e.data)
            obs = e.data[i][k]
            check(obs.a == e.whole[k].a and obs.barrier == e.whole[k].barrier, "mismatched anchor")
            check(obs.hit(floor) == (obs.b - obs.a > limits[k]), "inconsistent flag")
            check(hat["subtract"] - (obs.b - obs.a) == residual[k], "different error across members")
            if obs.hit(floor):
                flags.add(k)
            for name, z in hat.items():
                if z > limits[k]:
                    predictions[name].add(k)
        for method, guess in predictions.items():
            table.append(
                dict(
                    event=e.pr,
                    n=n,
                    scope=scope,
                    retained=m.number,
                    method=method,
                    d=len(keys),
                    observed=len(flags),
                    forecast=len(guess),
                    common=len(flags & guess),
                    actual_clear=int(not flags),
                    predicted_clear=int(not guess),
                    false_clear=int(bool(flags) and not guess),
                    false_alarm=int(not flags and bool(guess)),
                )
            )
    fields = None
    if not floor:
        previous = evaluate(e, keys, scope)
        clear = sum(r["actual_clear"] for r in table if r["method"] == "subtract")
        a, b = previous["subtract_count"], previous["remain_count"]
        x, y = corrected(n, a, clear > 0), corrected(n, b, clear > 0)
        check(b == y, "parent-anchored singleton mismatch")
        fields = dict(
            event=e.pr,
            n=n,
            scope=scope,
            d=len(keys),
            clear=clear,
            subtract=a,
            remain=b,
            fixed_subtract=x,
            fixed_remain=y,
            requires_all_despite_clear=int(a == n and clear > 0),
            predicts_one_retained_despite_none=int(a == n - 1 and not clear),
            changed=int(a != x),
            different=int(a != b),
            fixed_different=int(x != y),
            fixed_one_disagrees=int((x == 1) != (y == 1)),
        )
    return table, fields


def compare(reader):
    out = []
    anchors = []
    for e in reader.cohort():
        keys = e.flags()
        if not keys or len(keys) != len(e.common(keys)):
            continue
        for scope, group in [
            ("all", keys),
            ("primary", e.flags(primary=True)),
            ("full", [k for k in keys if e.cells[k]["scenario"] == "full"]),
            ("incremental", [k for k in keys if e.cells[k]["scenario"].startswith("incr-")]),
            ("0.5%", e.flags(bp=50)),
        ]:
            if group:
                table, summary = event(e, group, scope, 50 if scope == "0.5%" else 0)
                out.extend(table)
                if summary:
                    anchors.append(summary)
    return out, anchors


def summarize(table):
    groups = defaultdict(lambda: defaultdict(list))
    for r in table:
        groups[r["scope"], r["method"]][r["event"]].append(r)
        if r["scope"] == "all" and r["n"] <= 5:
            groups["small", r["method"]][r["event"]].append(r)
    for (scope, method), group in groups.items():
        blocks = list(group.values())
        flat = [r for block in blocks for r in block]
        ans = dict(scope=scope, method=method, events=len(blocks), members=len(flat))
        for key in ("actual_clear", "predicted_clear", "false_clear", "false_alarm"):
            ans[key] = sum(r[key] for r in flat)
            ans[key + "_events"] = sum(any(r[key] for r in block) for block in blocks)
            ans[key + "_mean"] = mean(mean(r[key] for r in block) for block in blocks)
        ans["wrong_events"] = sum(
            any(r["actual_clear"] != r["predicted_clear"] for r in b) for b in blocks
        )
        ans["wrong_mean"] = ans["false_clear_mean"] + ans["false_alarm_mean"]
        yield ans


def anchor_summary(anchors):
    for key in ("all", "primary", "full", "incremental", "small"):
        group = [
            r
            for r in anchors
            if r["scope"] == key or (key == "small" and r["scope"] == "all" and r["n"] <= 5)
        ]
        yield dict(
            scope=key,
            n=len(group),
            some_clear=sum(r["clear"] > 0 for r in group),
            **{
                field: sum(r[field] for r in group)
                for field in (
                    "requires_all_despite_clear",
                    "predicts_one_retained_despite_none",
                    "changed",
                    "different",
                    "fixed_different",
                    "fixed_one_disagrees",
                )
            },
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ARCHIVE)
    p.add_argument("--output", type=Path, default=ROOT / "results")
    args = p.parse_args()
    observations, fixed = compare(Reader(args.input))
    write(args.output / "remainders.csv", observations)
    write(args.output / "coherence.csv", fixed)
    write(args.output / "remainder_summary.csv", list(summarize(observations)))
    write(args.output / "coherence_summary.csv", list(anchor_summary(fixed)))
    print("observed and predicted decisions", len(observations), "anchored projections", len(fixed))
