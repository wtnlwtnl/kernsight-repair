"""Compare corroboration of selected, reviewed MongoDB candidates under two units of analysis."""

from __future__ import annotations

import argparse
import gzip
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

import mongo_data as cohort
import mongo_trial as trial
import numpy as np

BATCH = ("bipec", "otava")
RUNS = ("two25", "two05")
KNOWN = ("median25", "median05", "mw")
FIRST = (*BATCH, *RUNS)


def starts(values, floor):
    """Return start indices, including 16 if the first two post-warm samples are high."""
    ref = values[:16]
    ratio = values / np.median(ref)
    warm = ratio[:16]
    bound = max(floor, 1 + 4 * 1.4826 * np.median(np.abs(warm - np.median(warm))))
    high = ratio > bound
    return [
        i
        for i in range(16, len(values) - 1)
        if high[i] and high[i + 1] and (i == 16 or not high[i - 1])
    ]


def mann_whitney(left, right):
    """Two-sided asymptotic rank sum with continuity and tie corrections."""
    n, m = len(left), len(right)
    total = n + m
    u = sum(2 * int(a > b) + int(a == b) for a in left for b in right) / 2
    ties = sum(count**3 - count for count in Counter([*left, *right]).values())
    var = n * m * ((total + 1) - ties / (total * (total - 1))) / 12
    if var <= 0:
        return 1.0
    z = max(0, abs(u - n * m / 2) - 0.5) / math.sqrt(var)
    return math.erfc(z / math.sqrt(2))


def first_up(x, name, scans):
    for j, (at, _, points) in enumerate(scans["points"]):
        if name == "otava":
            forward = scans["forward"][j][1]
            rising = any(
                split >= 16 and value > 0 for split, value in zip(points, forward, strict=True)
            )
        else:
            bounds = [0, *points, at + 1]
            rising = any(
                split >= 16 and x[split : bounds[i + 2]].mean() > x[bounds[i] : split].mean()
                for i, split in enumerate(points)
            )
        if rising:
            return at
    return None


def classify(row, record):
    trial.inspect(row, record)
    results = record["results"]
    short = np.array(row["values"][-36:], dtype=float)
    screening = {
        key: sorted(starts(short, floor) + starts(1 / short, floor))
        for key, floor in zip(RUNS, (1.25, 1.05), strict=True)
    }
    a, b = median(short[12:24]), median(short[24:])
    ratio = float(max(a, b) / min(a, b))
    p = mann_whitney(short[12:24], short[24:])
    decision = {"median25": ratio > 1.25, "median05": ratio > 1.05, "mw": p < 0.05}
    distances = {}
    arrivals = {}
    for tag, values, positions in trial.windows(row):
        scan = results[tag]
        if tag == "first":
            cost = trial.normalize(values)[:, 0]
            for name in BATCH:
                arrivals[name] = first_up(cost, name, scan[name])
            for name, floor in zip(RUNS, (1.25, 1.05), strict=True):
                ans = starts(values, floor)
                arrivals[name] = ans[0] + 1 if ans else None
            continue
        event = positions[-1] - 11
        at = {}
        for name in BATCH:
            points = scan[name]["points"]
            at[name] = points[0][2] if points else []
        for key, splits in {**at, **screening}.items():
            target = event if key in BATCH else 24
            distances[f"{tag}_{key}"] = min((abs(s - target) for s in splits), default=None)
    return {
        "id": row["id"],
        "commit": row["commit"],
        "series": row["series"],
        "test": row["test"],
        "project": row["project"],
        "order": row["order"],
        "rate": trial.orient(row) < 0,
        "positive": row["label"] == "true_positive",
        "distance": distances,
        "known": decision,
        "location_p": p,
        "median_ratio": ratio,
        "first": arrivals,
    }


def confusion(labels, guesses):
    n = Counter(zip(labels, guesses, strict=True))
    return {"tp": n[True, True], "fn": n[True, False], "fp": n[False, True], "tn": n[False, False]}


def measure(rows, guesses):
    """Average within-label commit rates. A mixed revision can contribute to both terms."""
    labels = [r["positive"] for r in rows]
    by_label = {False: defaultdict(list), True: defaultdict(list)}
    revisions = defaultdict(list)
    for r, y in zip(rows, guesses, strict=True):
        by_label[r["positive"]][r["commit"]].append(y)
        revisions[r["commit"]].append((r["positive"], y))
    rates = [
        mean(mean(v) for v in by_label[b].values()) if by_label[b] else None for b in (True, False)
    ]
    tpr, fpr = rates
    y_true = [any(v[0] for v in vals) for vals in revisions.values()]
    y_pred = [any(v[1] for v in vals) for vals in revisions.values()]
    return {
        "alert": confusion(labels, guesses),
        "any": confusion(y_true, y_pred),
        "confirmed_rate": tpr,
        "dismissed_rate": fpr,
        "balanced": None if None in rates else (1 + tpr - fpr) / 2,
    }


def describe(rows):
    labels = {b: {r["commit"] for r in rows if r["positive"] == b} for b in (True, False)}
    return {
        "alerts": len(rows),
        "positive": sum(r["positive"] for r in rows),
        "commits": len(labels[True] | labels[False]),
        "mixed": len(labels[True] & labels[False]),
        "positive_commits": len(labels[True]),
        "negative_commits": len(labels[False]),
        "series": len({r["series"] for r in rows}),
        "tests": len({r["test"] for r in rows}),
        "builds": len({(r["project"], r["order"]) for r in rows}),
        "projects": len({r["project"] for r in rows}),
    }


def scores(rows, paired):
    out = describe(rows)
    for metric in KNOWN:
        out[metric] = measure(rows, [r["known"][metric] for r in rows])
    for tag in ("short", "long") if paired else ("short",):
        for detector in (*BATCH, *RUNS):
            key = f"{tag}_{detector}"
            offset = [r["distance"][key] for r in rows]
            out[key] = measure(rows, [x is not None and x <= 2 for x in offset])
            out[key + "_exact"] = measure(rows, [x == 0 for x in offset])
    return out


def strata(rows, paired=False):
    counts = Counter(r["commit"] for r in rows)
    removed = sorted(counts, key=lambda k: (-counts[k], k))[:5]
    main = {"performance", "sys-perf"}
    groups = {
        "all": rows,
        "without_five": [r for r in rows if r["commit"] not in removed],
        "rates": [r for r in rows if r["rate"]],
        "latencies": [r for r in rows if not r["rate"]],
        "main": [r for r in rows if r["project"] in main],
        "versioned": [r for r in rows if r["project"] not in main],
    }
    return {
        "removed": [[k, counts[k]] for k in removed],
        **{name: scores(group, paired) for name, group in groups.items()},
    }


def deployment(rows):
    filtered = [r for r in rows if r["first"]]

    def outcomes(group, key):
        times = [r["first"][key] for r in group]
        early = sum(t is not None and t < 24 for t in times)
        delay = [t - 24 for t in times if t is not None and t >= 24]
        return {
            "total": len(times),
            "early": early,
            "silent": times.count(None),
            "timely": len(delay),
            "median": median(delay) if delay else None,
        }

    return {
        "cohort": describe(filtered),
        **{
            key: {
                "all": outcomes(filtered, key),
                "confirmed": outcomes([r for r in filtered if r["positive"]], key),
                "dismissed": outcomes([r for r in filtered if not r["positive"]], key),
                "agreement": measure(
                    filtered,
                    [r["first"][key] is not None and r["first"][key] >= 24 for r in filtered],
                ),
            }
            for key in FIRST
        },
    }


def study(root, out):
    trial.check(root, json.loads((out / "machine.json").read_text()))
    rows = []
    accounting = defaultdict(Counter)
    with gzip.open(out / trial.RAW, "rt") as src:
        for x, y in zip(cohort.load(root), map(json.loads, src), strict=True):
            rows.append(classify(x, y))
            for key, detectors in y["results"].items():
                for name, answer in detectors.items():
                    sums = accounting[f"{key}_{name}"]
                    sums.update(
                        {
                            "calls": answer["calls"],
                            "ns": answer["ns"],
                            "errors": len(answer["errors"]),
                            "constant": answer["constant"],
                        }
                    )
                    sums.update(err[2] for err in answer["errors"])
    paired = [r for r in rows if "long_otava" in r["distance"]]
    if len(paired) != cohort.LENGTHS[412]:
        raise ValueError("Missing long histories")
    return {
        "all": strata(rows),
        "paired": strata(paired, True),
        "deployment": deployment(rows),
        "execution": dict(accounting),
    }, rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results/mongo"))
    cli.add_argument("--out", type=Path, default=Path("runs/mongo"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    table, records = study(args.root, args.out)
    path = args.out / "study.json"
    decisions = args.out / "decisions.jsonl.gz"
    if args.verify:
        with gzip.open(decisions, "rt") as src:
            if records != list(map(json.loads, src)) or table != json.loads(path.read_text()):
                raise ValueError("Inconsistent classification or metric")
    else:
        raw = "".join(json.dumps(r, separators=(",", ":"), allow_nan=False) + "\n" for r in records)
        with decisions.open("xb") as f:
            f.write(gzip.compress(raw.encode(), mtime=0))
        with path.open("x") as f:
            json.dump(table, f, indent=2, sort_keys=True, allow_nan=False)
            f.write("\n")
    print("alerts", table["all"]["all"]["alerts"], "revisions", table["all"]["all"]["commits"])


if __name__ == "__main__":
    main()
