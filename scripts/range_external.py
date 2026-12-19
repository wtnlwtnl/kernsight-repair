"""Exact finite-population coverage for nested budgets and freely reported margins."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

import grade_external as original
import numpy as np
import workload_trial as w

from kernsight import finite, grades, pilot, ranges
from kernsight import range_exact as exact


def score(installed, old, candidate):
    """Exact comparisons. Stored numerators and denominators are positive integers."""
    a, b = candidate
    x, y = installed
    p, q = old
    first = 10000 - (10000 * a * y) // (b * x)
    # Last whole step we can subtract from the old cap and still meet it.
    slack = 15000 - (10000 * a * q + b * p - 1) // (b * p)
    limit = min(slack, first - 2001)
    violation = max(-slack - 1, 2000 - first)
    return (
        1 + min(limit, 2000) if limit >= 0 else -1,
        1 + min(violation, 2000) if violation >= 0 else -1,
        max(first, 0) if slack >= 0 else 0,
    )


def prepare(costs, row, mask):
    after, before = costs[row[0]], costs[row[-1]]
    votes = []
    margins = []
    for j, key in enumerate(pilot.subsets(mask)):
        measurements = [score(*a) for a in zip(after, before, costs[row[key]], strict=True)]
        votes.append(tuple(t[int(j > 0)] for t in measurements))
        margins.append(tuple(t[2] for t in measurements))
    return tuple(zip(*votes, strict=True)), tuple(zip(*margins, strict=True))


def evaluate(levels, margins, plan):
    size = len(levels)
    total = size**plan.n
    cols = tuple(zip(*levels, strict=True))
    truth, wrong = exact.anchored(levels, plan)
    doc = {"any_overstatement": wrong}
    for level in (0, 101, 501, 1001, 2001):
        n, ok = exact.pass_at(cols, level, size, plan)
        if ok != (truth >= level):
            raise ValueError("Invalid endpoint")
        doc[f"declared_{level}"] = n
        doc[f"correct_{level}"] = n * ok
    for tag, m in (("point", 1), ("two", min(len(cols), 2)), ("conditions", len(cols))):
        design = grades.Design(plan.n, ranges.threshold(plan.n, m))
        retain, error, width = exact.free(margins, design)
        if tag != "point" and 20 * error > total:
            raise ValueError("Free range exceeds size")
        doc[f"{tag}_nonempty"] = retain
        doc[f"{tag}_error"] = error
        doc[f"{tag}_width"] = width
    if wrong * 20 > total or doc["declared_0"] > doc["point_nonempty"]:
        raise ValueError("Incorrect error control or pointwise law")
    return doc


def summarize(d, rows, bits, costs, reference):
    size = len(costs[0])
    scale = size ** (original.CAP[d] + 3)
    arms = pilot.family(tuple(range(d)))
    possible = np.any(2 * w.POPCOUNT[bits[:, arms]] > size, axis=1)
    if len(rows) != reference["n"] or int(possible.sum()) != reference["opportunity"]:
        raise ValueError("The source population has changed")
    all_outcomes = Counter()
    conditional = Counter()
    worst = Counter()
    absolute = Counter()
    above = 0
    examples = []
    for idx in np.flatnonzero(bits[:, arms].any(axis=1)):
        ballots = [
            sum((1 << i) for i, a in enumerate(arms) if int(bits[idx, a]) & (1 << w0))
            for w0 in range(size)
        ]
        visits = finite.pilot_choices(tuple(sorted(Counter(ballots).items())), len(arms))
        outcome = Counter()
        for j, (arm, times) in enumerate(zip(arms, visits[1:], strict=True)):
            if not times:
                continue
            plan = original.plan_for(d, j, "levels", True)
            multiplier = times * size ** (original.CAP[d] - plan.n)
            levels, margins = prepare(costs, rows[idx], arm)
            if any((x[0] >= 0) != bool(v & (1 << j)) for x, v in zip(levels, ballots, strict=True)):
                raise ValueError("Different gain at the anchor")
            response = evaluate(levels, margins, plan)
            outcome.update({k: t * multiplier for k, t in response.items()})
            for k in ("any_overstatement", "point_error", "two_error", "conditions_error"):
                absolute[k] = max(absolute[k], response[k] * size ** (original.CAP[d] + 3 - plan.n))
        for k in absolute:
            worst[k] = max(worst[k], outcome[k])
        if 20 * outcome["point_error"] > scale:
            above += 1
            examples.append(
                {
                    "position": int(idx),
                    "vectors": [int(v) for v in rows[idx]],
                    "pilot_histogram": list(visits),
                    "scale": scale,
                    "counts": {
                        k: outcome[k]
                        for k in (
                            "any_overstatement",
                            "point_error",
                            "two_error",
                            "declared_0",
                            "declared_501",
                        )
                    },
                }
            )
        all_outcomes.update(outcome)
        if possible[idx]:
            conditional.update(outcome)
    scores = {k: v / (scale * len(rows)) for k, v in all_outcomes.items()}
    if reference["analysis"]["sized"]["levels"]["all"]["activated"] != scores.get("declared_0", 0):
        raise ValueError("Different selection or confirmation probability")
    return {
        "n": len(rows),
        "opportunity": int(possible.sum()),
        "all": scores,
        "opportune": {k: v / (scale * int(possible.sum())) for k, v in conditional.items()}
        if possible.any()
        else None,
        "worst": {k: v / scale for k, v in worst.items()},
        "conditional_on_nomination": {k: v / scale for k, v in absolute.items()},
        "unadjusted_above_five": above,
        "examples": examples,
    }


def study(source):
    doc = w.read(source / "workloads.json.gz")
    prior = json.loads((source / "grades.json").read_text())["systems"]
    if doc["version"] != w.version() or w.db.PROVENANCE != doc["credit"]:
        raise ValueError("Incorrect source snapshot")
    results = {}
    for name, table in doc["systems"].items():
        configs, _, cells = zip(*table["vectors"], strict=True)
        _, cubes = w.db.faces(table["options"], configs, w.db.FROZEN.get(name, set()))
        ranks, caps = w.db.thresholds(cells)
        costs = [[Fraction(v).as_integer_ratio() for v in r] for r in cells]
        results[name] = {}
        for d in (2, 3):
            if d not in cubes:
                continue
            rows = w.oriented(np.asarray(cubes[d]))
            bits = w.bitsets(rows, ranks, caps, 20, True)
            report = summarize(d, rows, bits, costs, prior[name][str(d)])
            for example in report["examples"]:
                example["source_ids"] = [table["vectors"][i][1] for i in example["vectors"]]
            results[name][str(d)] = report
            print(
                name,
                d,
                report["n"],
                report["opportunity"],
                report["unadjusted_above_five"],
                report["worst"],
                flush=True,
            )
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=Path("results/workloads"))
    p.add_argument("--out", type=Path, default=Path("runs/workloads"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    doc = study(args.source)
    dest = args.out / "ranges.json"
    if args.verify:
        if doc != json.loads(dest.read_text()):
            raise ValueError("Incorrect range probabilities")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        with dest.open("x") as f:
            json.dump(doc, f, indent=2, allow_nan=False)
            f.write("\n")


if __name__ == "__main__":
    main()
