"""Check partial answers under preassigned and step-down tests on historical tables."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from fractions import Fraction
from functools import lru_cache
from math import comb
from pathlib import Path

import waiver_study
from deadline_reference import Reference

from kernsight import ordering

COMPARISONS = ("original", "known", "ordered", "numeric", "score", "holm")


@lru_cache
def pvalue(n, count):
    return Fraction(sum(comb(n, x) for x in range(count, n + 1)), 2**n)


def holm(values):
    passed = set()
    for j in sorted(values, key=values.get):
        if values[j] > Fraction(1, 20 * (len(values) - len(passed))):
            break
        passed.add(j)
    return passed


def prefix(groups, passed):
    selected = set()
    for group in groups:
        if not set(group) <= passed:
            break
        selected.update(group)
    return selected


def priority_groups(seq, first):
    by_value = defaultdict(list)
    if first:
        yield [seq.first]
    for j in seq.choices:
        if not first or j != seq.first:
            s = seq.scores[j]
            by_value[s.votes, s.radius_bp].append(j)
    for score in sorted(by_value, reverse=True):
        yield by_value[score]


def confirm(seq, c):
    """Check the actual policy and three separate alternatives, before scoring."""
    plan = seq.base
    fresh = c.fresh(plan.design.n)
    result = seq.confirm(fresh, c.guard)
    pilot = Reference(plan, c.rows[:3], c.guard)
    confirm = Reference(plan, fresh, c.guard)
    p = {}
    for j, a in pilot.choices.items():
        r = seq.scores[j]
        if (
            min(pilot.facts(a, j, 0)) != r.votes
            or r.radius_bp >= 0
            and min(pilot.facts(a, j, r.radius_bp)) < 2
            or r.radius_bp < 2000
            and min(pilot.facts(a, j, r.radius_bp + 1)) >= 2
        ):
            raise ArithmeticError("Pilot score mismatch")
        if j in seq.choices:
            p[j] = (
                pvalue(plan.design.n, min(confirm.facts(a, j, 0)))
                if confirm.clean[a]
                else Fraction(1)
            )
    passed = {j for j in p if p[j] <= Fraction(1, 20)}
    covered = prefix(priority_groups(seq, True), passed)
    if result.covered != covered:
        raise ArithmeticError("Confirmation mismatch")
    plain = [(seq.first,), *((j,) for j in sorted(p) if j != seq.first)]
    return result, {
        "ordered": sorted(covered),
        "score": sorted(prefix(priority_groups(seq, False), passed)),
        "numeric": sorted(prefix(plain, passed)),
        "holm": sorted(holm(p)),
    }


def evaluate(series, c, archived):
    if (c.spec["index"], c.active) != (archived["index"], archived["active"]):
        raise ValueError("Changed exposure")
    width = archived["width"]
    zeros = [0] * (1 << width)
    baseline = archived.get("staged", zeros)
    if archived["allowance"] not in (-1, 0, width):
        raise ValueError("Expected original anchor or full report")
    row = {
        "series": series,
        "index": c.spec["index"],
        "active": c.active,
        "width": width,
        "kind": "absent",
        "calls": 21 if c.active else 0,
        "base_calls": 21 if c.active else 0,
        "original": baseline,
        "known": archived.get("known", zeros),
        **{k: zeros for k in COMPARISONS[2:]},
    }
    if not c.active:
        return row
    seq = ordering.freeze(c.rows[:3], c.target, c.rank)
    if not seq:
        if archived["pilot"][-1] or archived["pilot"][0] or any(baseline):
            raise ValueError("Missing prior proposal")
        return row
    plan = seq.base
    if plan.rule.default != archived["pilot"][seq.first] or seq.fallback == bool(
        archived["pilot"][-1]
    ):
        raise ValueError("Changed nomination")
    result, accepted = confirm(seq, c)
    held = Reference(plan, c.held, c.guard)
    assessments = []
    for j, a in held.choices.items():
        passed = held.clean[a] and min(held.facts(a, j, 0)) > len(c.held) // 2
        assessments.append(a if passed else -a)
    row.update(
        calls=plan.cost,
        base_calls=21 if seq.fallback else plan.cost,
        kind="fallback" if seq.fallback else "anchor",
        scores=[[v.votes, v.radius_bp] for v in seq.scores],
        considered=list(seq.choices),
        **{
            k: [a if j in cells else 0 for j, a in enumerate(assessments)]
            for k, cells in accepted.items()
        },
    )
    if (
        result.complete != (archived["allowance"] == width)
        or any(a and a != b for a, b in zip(baseline, row["ordered"], strict=True))
        or row["ordered"][-1] != baseline[-1]
        or result.radius_bp != archived.get("radius_bp", 0)
    ):
        raise ValueError("Original decisions not retained")
    return row


def summarize(rows):
    methods = {}
    for k in COMPARISONS:
        count = Counter()
        for r in rows:
            result = r[k]
            other = r["ordered"]
            count["any"] += int(any(result))
            count["all_offered_supported"] += int(any(result) and min(result) >= 0)
            count["complete"] += int(all(result))
            count["supported_complete"] += int(min(result) > 0)
            count["anchor"] += int(bool(result[-1]))
            count["supported_anchor"] += int(result[-1] > 0)
            count["supported"] += sum(a > 0 for a in result)
            count["unsupported"] += sum(a < 0 for a in result)
            count["win_vs_ordered"] += sum(x > 0 >= y for x, y in zip(result, other, strict=True))
            count["loss_vs_ordered"] += sum(x <= 0 < y for x, y in zip(result, other, strict=True))
            if r["kind"] == "fallback":
                count["fallback_supported"] += sum(a > 0 for a in result)
                count["fallback_unsupported"] += sum(a < 0 for a in result)
        methods[k] = dict(count)
    return {
        "n": len(rows),
        "kinds": dict(Counter(r["kind"] for r in rows)),
        "calls": sum(r["calls"] for r in rows),
        "base_calls": sum(r["base_calls"] for r in rows),
        "methods": methods,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("results"))
    parser.add_argument("--out", type=Path, default=Path("runs/ordering"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    with gzip.open(args.root / "waivers" / "cases.jsonl.gz", "rt") as f:
        old = {(r["series"], r["index"]): r for r in map(json.loads, f)}
    data = defaultdict(list)
    for key, c in waiver_study.series(args.root):
        row = evaluate(key, c, old.pop((key, c.spec["index"])))
        data[key].append(row)
        if len(data[key]) % 200 == 0:
            print(key, len(data[key]), flush=True)
    if old:
        raise ValueError("Missing cases")
    summary = {k: summarize(rows) for k, rows in data.items()}
    records = [record for rows in data.values() for record in rows]
    report = args.out / "study.json"
    ledger = args.out / "cases.jsonl.gz"
    if args.verify:
        with gzip.open(ledger, "rt") as f:
            if json.loads(report.read_text()) != summary or list(map(json.loads, f)) != records:
                raise ValueError("Ordering results changed")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        with report.open("x") as f:
            json.dump(summary, f, sort_keys=True, indent=2)
            f.write("\n")
        with ledger.open("xb") as dest, gzip.GzipFile(fileobj=dest, mode="wb", mtime=0) as f:
            for row in records:
                f.write((json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode())
    for key, t in summary.items():
        print(key, [t["methods"][k]["supported"] for k in COMPARISONS])


if __name__ == "__main__":
    main()
