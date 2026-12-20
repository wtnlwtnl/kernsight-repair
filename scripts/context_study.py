"""Analyze the predeclared crossover, including the two-sided exact assignment test."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import median

import catalog_trial
import context_trial as ct

from kernsight import ranges

POINTS = ("anchor", "statement", "five")
FIVE = 501


def randomization(verdicts, positions):
    """Exact contrast distribution for a uniform assignment of one large period per episode."""
    if not verdicts or len(verdicts) != len(positions):
        raise ValueError("Missing observations or assignments")
    shifted = Counter({0: 1})
    observed = 0
    for triplet, assignment in zip(verdicts, positions, strict=True):
        if len(triplet) != 3 or any(t not in (0, 1) for t in triplet) or assignment not in range(3):
            raise ValueError("Expected triples of binary period outcomes")
        changes = [3 * int(t) - sum(triplet) for t in triplet]
        observed += changes[assignment]
        new = Counter()
        for old, weight in shifted.items():
            for shift in changes:
                new[old + shift] += weight
        shifted = new
    total = sum(shifted.values())
    extreme = sum(count for delta, count in shifted.items() if abs(delta) >= abs(observed))
    if (
        total != 3 ** len(verdicts)
        or shifted[observed] <= 0
        or sum(a * n for a, n in shifted.items())
    ):
        raise ValueError("Inconsistent exact randomization distribution")
    return {
        "episodes": len(verdicts),
        "full_minus_small_mean": observed / 2,
        "percentage_points": 50 * observed / len(verdicts),
        "extreme": extreme,
        "possible": total,
        "two_sided": extreme / total,
    }


def evaluate(case, blocks):
    m = case["arm"]
    limits = tuple(case["limits"])
    geometry = ranges.Geometry(sum(limits), limits, local=False)
    n = len(blocks)
    if n != ct.N or len({r.token for r in blocks}) != n:
        raise ValueError("Incomplete period")
    scores = [geometry.votes(row, m)[0] for row in blocks]
    veto = any(not r.valid[m] for r in blocks)
    level = -1 if veto else ranges.level(scores, n // 2 + 1)
    if level != ranges.dense(geometry, m, blocks, n // 2 + 1):
        raise ValueError("Inconsistent period level")
    result = {
        "level": level,
        "veto": veto,
        "elapsed_current": median(sum(r.elapsed[0]) for r in blocks),
        "elapsed_nominee": median(sum(r.elapsed[m]) for r in blocks),
    }
    for key, target in [("anchor", 0), ("statement", case["statement"]), ("five", FIVE)]:
        counts = [sum(y >= target for y in v) for v in zip(*scores, strict=True)]
        support = min(counts)
        result[key] = level >= target
        result[key + "_votes"] = support
        if veto:
            status = "veto"
        elif support > n // 2:
            status = "supported"
        elif any(not r.valid[j] for r in blocks for j in ct.common(case)):
            status = "incomplete"
        elif support == n // 2:
            status = "tie"
        elif counts[0] < n // 2 and min(counts[1:], default=n) < n // 2:
            status = "both"
        elif counts[0] < n // 2:
            status = "too_slow"
        else:
            status = "smaller_suffices"
        if result[key] != (status == "supported"):
            raise ValueError("Incorrect threshold decision")
        result[key + "_reason"] = status
    return result


def trial(case, doc, periods):
    j = doc["large"]
    measured = [evaluate(case, v) for v in periods]
    before, after = [v for i, v in enumerate(measured) if i != j]
    base = {
        "index": case["index"],
        "mode": case["mode"],
        "arm": case["arm"],
        "claim": case["statement"],
        "prior": case["prior"],
        "large_position": j,
        "executions": sum(len(row[1]) for part in doc["periods"] for row in part),
        "mismatches": sum(len(row[3]) for part in doc["periods"] for row in part),
    }
    expected = ct.N * (len(catalog_trial.FULL) + 2 * len(ct.common(case)))
    if expected != base["executions"]:
        raise ValueError("Wrong number of scheduled executions")
    for prefix, part in (("first", before), ("second", after), ("full", measured[j])):
        base.update({prefix + "_" + x: value for x, value in part.items()})
    for key in ("current", "nominee"):
        field = "_elapsed_" + key
        base[key + "_ratio"] = base["full" + field] / (
            (base["first" + field] + base["second" + field]) / 2
        )
    return base


def diagnostic(rows, key):
    tied = Counter()
    full = Counter()
    first = Counter()
    second = Counter()
    means = []
    for x in rows:
        a, b, c = (x[p + "_" + key] for p in ("full", "first", "second"))
        full[x["full_" + key + "_reason"]] += 1
        first[x["first_" + key + "_reason"]] += 1
        second[x["second_" + key + "_reason"]] += 1
        tied["".join(str(int(v)) for v in (a, b, c))] += 1
        means.append(2 * int(a) - int(b) - int(c))
    return {
        "n": len(rows),
        "counts_full_first_second": dict(tied),
        "full": dict(full),
        "first": dict(first),
        "second": dict(second),
        "full_minus_small_mean": sum(means) / 2,
        "disagree_small": sum(v for k, v in tied.items() if k[1] != k[2]),
        "disagree_first_full": sum(v for k, v in tied.items() if k[0] != k[1]),
        "disagree_second_full": sum(v for k, v in tied.items() if k[0] != k[2]),
    }


def report(rows):
    fields = ("current_ratio", "nominee_ratio")
    return {
        "anchor": diagnostic(rows, "anchor"),
        "statement": diagnostic(rows, "statement"),
        "five": diagnostic([x for x in rows if x["claim"] >= FIVE], "five"),
        "median_full_over_mean_small": {k: median(x[k] for x in rows) for k in fields}
        if rows
        else None,
        "executions": sum(x["executions"] for x in rows),
        "mismatches": sum(x["mismatches"] for x in rows),
    }


def summarize(rows):
    y = []
    assignments = []
    for r in rows:
        j = r["large_position"]
        values = [r["first_statement"], r["second_statement"]]
        values.insert(j, r["full_statement"])
        y.append(values)
        assignments.append(j)
    test = randomization(y, assignments)
    main = report(rows)
    if test["full_minus_small_mean"] != main["statement"]["full_minus_small_mean"]:
        raise ValueError("Position coding error")
    return {
        "primary": test,
        "all": main,
        "mode": {m: report([r for r in rows if r["mode"] == m]) for m in ("direct", "joined")},
        "position": {
            str(j + 1): report([r for r in rows if r["large_position"] == j]) for j in range(3)
        },
        "prior": {
            str(k): report([r for r in rows if (r["prior"] >= r["claim"]) == k])
            for k in (True, False)
        },
        "prior_five": {
            str(k): report([r for r in rows if r["claim"] >= FIVE and (r["prior"] >= FIVE) == k])
            for k in (True, False)
        },
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/context"))
    cli.add_argument("--catalog", type=Path, default=Path("results/catalog"))
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--decisions", type=Path)
    args = cli.parse_args()
    rows = [trial(*values) for values in ct.stream(args.out, args.catalog)]
    doc = summarize(rows)
    path = args.out / "study.json"
    if args.verify:
        if json.loads(path.read_text()) != doc:
            raise ValueError("Different randomized assessment")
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
    for k in POINTS:
        print(k, doc["all"][k])


if __name__ == "__main__":
    main()
