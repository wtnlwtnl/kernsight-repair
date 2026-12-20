"""Compare a predeclared deadline choice with simultaneous partial and full rules."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

import imaging_trial
import policy_study as ps

from kernsight import deadlines as dd
from kernsight import pilot
from kernsight.policy_controls import Counts
from kernsight.waivers import Budget

SOURCES = ("discovery", "original", "one", "paths", "duck")
WIDTH = {"paths": 6}


def series(root):
    for key in SOURCES:
        for record in ps.recordings(root, key):
            if record.group == "standard":
                yield key, record
    for spec, data in imaging_trial.stream(root / "imaging", 0):
        if spec["group"] == "mixed":
            chart, rows, held, checks, _, _ = data
            t = chart.first("combined", "contract", 1)
            enabled = t is not None and t >= spec["change"]
            rank = chart.rank(t) if enabled else ()
            limits = tuple(map(float, 1.5 * chart.expected[0]))
            yield spec["mode"], ps.Case(spec, "mixed", enabled, limits, rank, rows, checks, held)


def fixed_choices(screen, target, rank):
    """Separate pilots, one per imagined owner. Do not use these as a menu."""
    family = pilot.family(rank)
    book = Counts(screen, target, family)
    return [next((a for a in family if book.passes(a, j, 2)), 0) for j in book.masks]


def decisions(case, width):
    """The calling code withholds every assessment outcome until after this step."""
    if len(case.rank) != 3 or len(case.limits) != width:
        raise ValueError("Unanticipated stage count or candidate count")
    proposals = fixed_choices(case.rows[:3], case.target, case.rank)
    arms = pilot.family(case.rank)
    n26 = Counts(case.fresh(26), case.target, arms)
    n13 = Counts(case.fresh(13), case.target, arms)
    table = {1: (n26, 18), 2: (n13, 10)}

    def passed(a, j):
        book, k = table[a.bit_count()]
        return case.guard[a] and book.passes(a, j, k)

    known = [a if a and passed(a, j) else 0 for j, a in enumerate(proposals)]
    plan = dd.plan(case.rows[:3], case.target, case.rank)
    if proposals[-1] != (plan.rule.default if plan else 0):
        raise ValueError("All-stage pilots disagree")
    proposed = {"pilot": proposals, "allowance": -1}
    staged = [0] * len(proposals)
    if plan:
        schedule = Budget.unit(plan)
        fresh = case.fresh(plan.design.n)
        result = schedule.confirm(fresh, case.guard)
        original = plan.confirm(fresh, case.guard)
        mapping = [plan.rule.lookup(j) for j in range(1 << width)]
        n, k = table[plan.rule.default.bit_count()]
        denied = [
            width - j.bit_count()
            for j, a in enumerate(mapping)
            if not case.guard[a] or not n.passes(a, j, k)
        ]
        if (
            result.allowance != min(denied, default=width + 1) - 1
            or result.complete != (original.level >= 1)
            or result.radius_bp != max(0, original.level - 1)
        ):
            raise ValueError("Compressed and explicit confirmations disagree")
        staged = [result.recommend(j) for j in range(1 << width)]
        proposed.update(
            mapping=mapping,
            allowance=result.allowance,
            first_gap=asdict(result.limiting) if result.limiting else None,
            radius_bp=result.radius_bp,
        )
    if staged[-1] != known[-1]:
        raise ValueError("All-stage confirmations disagree")
    return proposed, known, staged


def score(key, c):
    width = WIDTH.get(key, 3)
    row = {"series": key, "index": c.spec["index"], "width": width, "active": c.active}
    if not c.active:
        return {**row, "allowance": -1}
    proposed, known, staged = decisions(c, width)
    held = Counts(c.held, c.target, pilot.family(c.rank))
    k = len(c.held) // 2 + 1

    def checked(actions):
        return [
            a if not a or (c.guard[a] and held.passes(a, j, k)) else -a
            for j, a in enumerate(actions)
        ]

    return {**row, **proposed, "known": checked(known), "staged": checked(staged)}


def compare_prior(row, old):
    complete = row["allowance"] == row["width"]
    if (
        complete != old["complete"]
        or complete
        and row["mapping"] != old["choices"]
        or complete
        and all(a > 0 for a in row["staged"]) != old["supported"]
    ):
        raise ValueError("Original decisions or assessments changed")


def count(totals, pair):
    known, staged, base = pair
    totals["requests"] += 1
    for key, value in zip(("known", "staged", "base"), pair, strict=True):
        totals[key + "_offered"] += int(value != 0)
        totals[key + "_supported"] += int(value > 0)
        totals[key + "_unsupported"] += int(value < 0)
    for name, first, second in (("vs_known", staged, known), ("vs_base", staged, base)):
        totals[name + "_win"] += int(first > 0 >= second)
        totals[name + "_loss"] += int(first <= 0 < second)
        totals[name + "_different"] += int(first != 0 and second != 0 and abs(first) != abs(second))
        totals[name + "_both_supported_different"] += int(
            first > 0 and second > 0 and first != second
        )


def summarize(rows):
    width = rows[0]["width"]
    dist = Counter()
    supported = Counter()
    layers = defaultdict(Counter)
    total = Counter()
    partial = 0
    partial_supported = 0
    for row in rows:
        allowance = row["allowance"]
        dist[str(allowance)] += 1
        blank = [0] * (1 << width)
        staged = row.get("staged", blank)
        known = row.get("known", blank)
        if len(staged) != len(blank) or row["width"] != width:
            raise ValueError("Inconsistent width")
        if allowance >= 0 and min(staged) >= 0:
            supported[str(allowance)] += 1
        if 0 < allowance < width:
            partial += 1
            partial_supported += int(min(staged) >= 0)
        for j, (a, b) in enumerate(zip(known, staged, strict=True)):
            waived = width - j.bit_count()
            if (waived <= allowance) != (b != 0):
                raise ValueError("Invalid coverage")
            base = b if not waived or allowance == width else 0
            for table in (layers[str(waived)], total):
                count(table, (a, b, base))
    return {
        "n": len(rows),
        "active": sum(r["active"] for r in rows),
        "allowance": dict(dist),
        "supported_at_allowance": dict(supported),
        "partial": partial,
        "supported_partial": partial_supported,
        "all": dict(total),
        "by_waivers": {k: dict(t) for k, t in layers.items()},
    }


def compute(root):
    with gzip.open(root / "questions" / "cases.jsonl.gz", "rt") as f:
        old = {
            (r["series"], r["index"]): r
            for r in map(json.loads, f)
            if r["series"] in (*SOURCES, *imaging_trial.MODES)
        }
    rows = defaultdict(list)
    for key, case in series(root):
        row = score(key, case)
        compare_prior(row, old.pop((key, row["index"])))
        rows[key].append(row)
        if len(rows[key]) % 200 == 0:
            print(key, len(rows[key]), flush=True)
    if old:
        raise ValueError("Incomplete coverage of earlier records")
    return {key: summarize(records) for key, records in rows.items()}, [
        row for group in rows.values() for row in group
    ]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("results"))
    p.add_argument("--out", type=Path, default=Path("runs/waivers"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    summary, rows = compute(args.root)
    args.out.mkdir(exist_ok=True, parents=True)
    result = args.out / "study.json"
    entries = args.out / "cases.jsonl.gz"
    if args.verify:
        with gzip.open(entries, "rt") as f:
            if json.loads(result.read_text()) != summary or list(map(json.loads, f)) != rows:
                raise ValueError("Waiver decisions changed")
    else:
        with result.open("x") as f:
            json.dump(summary, f, sort_keys=True, indent=2)
            f.write("\n")
        with entries.open("xb") as dest, gzip.GzipFile(fileobj=dest, mode="wb", mtime=0) as f:
            for record in rows:
                f.write((json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode())
    for key, t in summary.items():
        print(key, t["n"], t["partial"], t["supported_partial"])


if __name__ == "__main__":
    main()
