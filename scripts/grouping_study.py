"""Independent verdicts and an exact paired assignment test of the loop-order contrast."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from math import comb
from pathlib import Path
from statistics import median

import context_study as cs
import grouping_trial as gt


def paired_test(corrected, broken):
    """Condition on the positions of all other periods. Only discordant pairs vary."""
    if any(type(n) is not int or n < 0 for n in (corrected, broken)):
        raise ValueError("Expected counts of paired disagreements")
    n = corrected + broken
    diff = corrected - broken
    tail = sum(comb(n, c) for c in range(n + 1) if abs(2 * c - n) >= abs(diff))
    return {
        "improved": corrected,
        "worsened": broken,
        "difference": diff,
        "extreme": tail,
        "possible": 2**n,
        "two_sided": tail / 2**n,
    }


def evaluate(case, doc, observations):
    labels = gt.positions(case)
    row = {
        "index": case["index"],
        "mode": case["mode"],
        "mask": case["arm"],
        "level": case["statement"],
        "calls": sum(len(p["order"]) for p in doc["periods"]),
        "errors": sum(len(p["errors"]) for p in doc["periods"]),
    }
    if row["calls"] != gt.prior.N * (3 * len(gt.prior.common(case)) + 2 * len(gt.cat.FULL)):
        raise ValueError("Unexpected work")
    for name in gt.PERIODS:
        data = cs.evaluate(case, observations[name])
        row[name + "_position"] = labels.index(name) + 1
        row.update({name + "_" + k: v for k, v in data.items()})
    return row


def endpoint(rows, key):
    group = [x for x in rows if key != "five" or x["level"] >= cs.FIVE]
    answers = {name: [x[name + "_" + key] for x in group] for name in gt.PERIODS}
    base = answers["dedicated"]
    disagree = {
        name: sum(d != y for d, y in zip(base, ys, strict=True)) for name, ys in answers.items()
    }
    matches = Counter(
        (d == i, d == g) for d, i, g in zip(base, answers["full_i"], answers["full_g"], strict=True)
    )
    if matches[False, True] - matches[True, False] != disagree["full_i"] - disagree["full_g"]:
        raise ValueError("Inconsistent paired contrast")
    return {
        "eligible": len(group),
        "support": {k: sum(ys) for k, ys in answers.items()},
        "disagreement": disagree,
        "corrected": matches[False, True],
        "broken": matches[True, False],
        "both_agree": matches[True, True],
        "both_differ": matches[False, False],
        "across_panels": {
            kind: sum(
                a != b
                for a, b in zip(answers["small_" + kind], answers["full_" + kind], strict=True)
            )
            for kind in ("i", "g")
        },
        "reasons": {
            name: dict(Counter(d[name + "_" + key + "_reason"] for d in group))
            for name in gt.PERIODS
        },
    }


def describe(rows):
    ratios = {}
    for name in gt.PERIODS:
        ratios[name] = {
            field: median(
                row[name + "_elapsed_" + field] / row["dedicated_elapsed_" + field] for row in rows
            )
            for field in ("current", "nominee")
        }
    return {
        **{k: endpoint(rows, k) for k in ("anchor", "statement", "five")},
        "ratios": ratios,
        "calls": sum(x["calls"] for x in rows),
        "errors": sum(x["errors"] for x in rows),
    }


def analyze(measured):
    rows = [evaluate(*x) for x in measured]
    if len(rows) != gt.prior.COUNT or len({d["index"] for d in rows}) != len(rows):
        raise ValueError("Incomplete cohort")
    full = describe(rows)
    e = full["statement"]
    primary = paired_test(e["corrected"], e["broken"])
    primary["difference_points"] = 100 * primary["difference"] / e["eligible"]
    positions = {}
    for i in range(1, 6):
        d = {}
        for name in gt.PERIODS:
            group = [x for x in rows if x[name + "_position"] == i]
            d[name] = {
                "n": len(group),
                "support": sum(x[name + "_statement"] for x in group),
                "disagreement": sum(
                    x[name + "_statement"] != x["dedicated_statement"] for x in group
                ),
            }
        positions[str(i)] = d
    return rows, {
        "primary": primary,
        "all": full,
        "position": positions,
        "mode": {m: describe([x for x in rows if x["mode"] == m]) for m in ("direct", "joined")},
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--catalog", type=Path, default=Path("results/catalog"))
    cli.add_argument("--out", type=Path, default=Path("runs/grouping"))
    cli.add_argument("--decisions", type=Path)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    rows, doc = analyze(gt.stream(args.out, args.catalog))
    path = args.out / "study.json"
    if args.verify:
        if json.loads(path.read_text()) != doc:
            raise ValueError("Changed grouping results")
    else:
        with path.open("x") as f:
            json.dump(doc, f, allow_nan=False, indent=2)
            f.write("\n")
    if args.decisions:
        with args.decisions.open("x", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(doc["primary"])
    for k in ("anchor", "statement", "five"):
        print(k, doc["all"][k]["disagreement"])


if __name__ == "__main__":
    main()
