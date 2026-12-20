"""Reconstruct the frozen Sakila claims and test the predeclared equal-work contrast."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import median

import schedule_trial as trial
from grouping_study import paired_test

from kernsight import ranges

FIVE = 501
POINTS = ("anchor", "statement", "five")


def under(ns, cap, bp):
    a, b = cap.as_integer_ratio()
    return ns * b * 15000 <= (15000 - bp) * a


def check_votes(case, rows, level):
    """Use exact comparisons, independent of the inverse threshold calculation."""
    arm = case["arm"]
    limits = case["limits"]
    votes = {}
    total = sum(limits)
    for m in trial.common(case)[1:]:
        delta = max(0, level - 1) * (1 if m == arm else -1)
        count = 0
        for row in rows:
            v = row.elapsed[m]
            if not row.valid[m]:
                continue
            timely = (
                sum(v) * 10000 < (8000 - delta) * sum(row.elapsed[0])
                and under(sum(v), total, delta)
                and (
                    m != arm
                    or level == 0
                    or all(under(x, y, delta) for x, y in zip(v, limits, strict=True))
                )
            )
            count += timely == (m == arm)
        votes[m] = count
    return votes


def verdict(case, rows):
    if len(rows) != trial.N or len({r.token for r in rows}) != trial.N:
        raise ValueError("Wrong assessment horizon")
    m = case["arm"]
    denied = any(not r.valid[m] for r in rows)
    geom = ranges.Geometry(sum(case["limits"]), tuple(case["limits"]), local=False)
    level = ranges.dense(geom, m, rows, trial.N // 2 + 1)
    result = {
        "endpoint": level,
        "veto": denied,
        "current": median(sum(r.elapsed[0]) for r in rows),
        "nominee": median(sum(r.elapsed[m]) for r in rows),
    }
    for name, target in zip(POINTS, (0, case["statement"], FIVE), strict=True):
        votes = check_votes(case, rows, target)
        least = min(votes.values())
        success = not denied and least > len(rows) // 2
        if success != (level >= target):
            raise ValueError("Direct votes and inverse counts disagree")
        if success:
            reason = "supported"
        elif denied:
            reason = "veto"
        elif least == len(rows) // 2:
            reason = "tie"
        elif votes[m] <= len(rows) // 2:
            reason = "insufficient_hits"
        else:
            reason = "insufficient_misses"
        result.update(
            {
                name: success,
                name + "_least": least,
                name + "_hits": votes[m],
                name + "_reason": reason,
            }
        )
    return result


def row(case, doc, data):
    record = {
        "index": case["index"],
        "size": case["arm"].bit_count(),
        "mask": case["arm"],
        "level": case["statement"],
        "calls": 0,
        "errors": 0,
    }
    for i, p in enumerate(doc["periods"]):
        name = p["name"]
        record["calls"] += len(p["order"])
        record["errors"] += len(p["errors"])
        record[name + "_position"] = i + 1
        record[name + "_wall"] = p["wall"]
        record.update({name + "_" + k: v for k, v in verdict(case, data[name]).items()})
    if record["calls"] != trial.N * (4 * 16 + 4 * len(trial.common(case))):
        raise ValueError("Incorrect trial size")
    return record


def contrast(group, key, base="dedicated"):
    answers = {name: [r[name + "_" + key] for r in group] for name in trial.PERIODS}
    d = answers[base]
    disagree = {name: sum(a != b for a, b in zip(d, y, strict=True)) for name, y in answers.items()}
    cross = Counter(
        (i == x, g == x) for x, i, g in zip(d, answers["full1"], answers["full8"], strict=True)
    )
    if cross[False, True] - cross[True, False] != disagree["full1"] - disagree["full8"]:
        raise ValueError("Mismatched paired contrast")
    return {
        "eligible": len(group),
        "support": {k: sum(v) for k, v in answers.items()},
        "disagreement": disagree,
        "corrected": cross[False, True],
        "broken": cross[True, False],
        "both_agree": cross[True, True],
        "both_differ": cross[False, False],
        "reasons": {
            name: dict(Counter(r[name + "_" + key + "_reason"] for r in group)) for name in answers
        },
    }


def describe(rows):
    return {
        "anchor": contrast(rows, "anchor"),
        "statement": contrast(rows, "statement"),
        "five": contrast([r for r in rows if r["level"] >= FIVE], "five"),
        "replicate_target": contrast(rows, "statement", "replicate"),
        "ratios": {
            name: {
                col: median(x[name + "_" + col] / x["dedicated_" + col] for x in rows)
                for col in ("current", "nominee")
            }
            for name in trial.PERIODS
        },
        "period_seconds": {
            name: sum(r[name + "_wall"] for r in rows) / 1e9 for name in trial.PERIODS
        },
        "calls": sum(r["calls"] for r in rows),
        "errors": sum(r["errors"] for r in rows),
    }


def analyze(stream):
    rows = [row(*x) for x in stream]
    if len(rows) != trial.TOTAL or len({r["index"] for r in rows}) != trial.TOTAL:
        raise ValueError("Incomplete or repeated case")
    all_rows = describe(rows)
    e = all_rows["statement"]
    primary = paired_test(e["corrected"], e["broken"])
    primary["difference_points"] = 100 * primary["difference"] / len(rows)
    positions = {}
    for i in range(1, len(trial.PERIODS) + 1):
        by_method = {}
        for name in trial.PERIODS:
            subset = [r for r in rows if r[name + "_position"] == i]
            by_method[name] = {
                "n": len(subset),
                "supported": sum(r[name + "_statement"] for r in subset),
                "disagreement": sum(
                    r[name + "_statement"] != r["dedicated_statement"] for r in subset
                ),
            }
        positions[str(i)] = by_method
    return rows, {
        "primary": primary,
        "all": all_rows,
        "size": {str(i): describe([r for r in rows if r["size"] == i]) for i in (1, 2)},
        "position": positions,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/schedule"))
    cli.add_argument("--paths", type=Path, default=Path("results/paths"))
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--decisions", type=Path)
    args = cli.parse_args()
    rows, summary = analyze(trial.stream(args.out, args.paths))
    path = args.out / "study.json"
    if args.verify:
        if json.loads(path.read_text()) != summary:
            raise ValueError("Sakila scheduling result changed")
    else:
        with path.open("x") as f:
            json.dump(summary, f, indent=2, allow_nan=False)
            f.write("\n")
    if args.decisions:
        with args.decisions.open("x", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(summary["primary"])
    for k in POINTS:
        print(k, summary["all"][k]["disagreement"])


if __name__ == "__main__":
    main()
