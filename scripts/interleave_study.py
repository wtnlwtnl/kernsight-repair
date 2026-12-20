"""Compare balanced input orders with a paired randomization test on the fixed cohort."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from math import ceil, gcd
from pathlib import Path
from statistics import median

import interleave_trial as trial
from redraw_study import ballots, image_claims

from kernsight import minimal, policy_controls

SCALE = 2600
VISITS = {
    "original": ("historical", "mixed", "repeat"),
    "reference": ("random", "mixed", "repeat"),
}


def swap(deltas):
    """Convolve the two equally likely signs, retaining all tied assignments."""
    if not deltas or any(type(x) is not int for x in deltas):
        raise ValueError("Integer paired contrasts required")
    counts = Counter({0: 1})
    scale = gcd(*deltas) or 1
    for d in sorted(map(abs, deltas)):
        x = d // scale
        more = Counter()
        for at, count in counts.items():
            more[at + x] += count
            more[at - x] += count
        counts = more
    actual = sum(deltas)
    mass = sum(counts.values())
    tail = sum(v for t, v in counts.items() if abs(t * scale) >= abs(actual))
    if mass != 2 ** len(deltas) or counts[actual // scale] <= 0 or not tail:
        raise ArithmeticError("Observed schedule not represented")
    return {
        "sum": actual,
        "assignments": mass,
        "as_extreme": tail,
        "p": tail / mass,
        "mean_pp": 100 * actual / (len(deltas) * SCALE),
    }


def compare(short, long, atoms):
    if (
        short.size not in (13, 26)
        or long.size != 200
        or set(short.tokens) & set(long.tokens)
        or len(atoms) != len(short.against)
        or short.eligible != long.eligible
    ):
        raise ValueError("Invalid partition")
    differences = []
    for x, y in zip(short.against, long.against, strict=True):
        differences.append(y.bit_count() * (SCALE // 200) - x.bit_count() * (SCALE // short.size))
    peak = max(range(len(atoms)), key=lambda j: abs(differences[j]))
    left = short.size - short.against[peak].bit_count()
    right = long.size - long.against[peak].bit_count()
    cutoff = 10 if short.size == 13 else 18
    return {
        "gap": abs(differences[peak]),
        "direction": differences[peak],
        "atom": list(atoms[peak]),
        "votes": [left, right],
        "minima": [short.minimum, long.minimum],
        "invalid": [short.veto.bit_count(), long.veto.bit_count()],
        "eligible": short.eligible,
        "confirm": short.eligible and short.veto == 0 and short.minimum >= cutoff,
        "held": long.supported,
    }


def ballot_groups(case, guards, data, label):
    ids = set(case[label])
    atoms = image_claims(case["choices"])
    left = [b for b in data if b.token in ids]
    right = [b for b in data if b.token not in ids]
    if {x.token for x in left} != ids:
        raise ValueError("Missing short image")
    scored = [ballots(rows, atoms, case["limits"], 0, guards) for rows in (left, right)]
    result = compare(*scored, atoms)
    # Compare every vote count to the existing independent, direct evaluation.
    target = minimal.Target(tuple(case["limits"]), (0, 1))
    for x, obs, endpoint in zip(scored, (left, right), ("confirm", "held"), strict=True):
        counts = policy_controls.Counts(obs, target, tuple(case["arms"][1:]))
        threshold = {13: 10, 26: 18, 200: 101}[len(obs)]
        if result[endpoint] != counts.confirms(case["choices"], threshold, guards):
            raise ValueError("Mismatched decision")
        for (a, j, hit), f in zip(atoms, x.against, strict=True):
            recorded = counts.table[a]
            votes = recorded.hits[j] if hit else recorded.valid - recorded.hits[j]
            if votes != len(obs) - f.bit_count():
                raise ValueError("Mismatched gap definition")
    return result


def span(ns):
    """Ratio of empirical 90th to 10th percentile (inverse empirical CDF)."""
    x = sorted(ns)
    if not x or x[0] <= 0:
        raise ValueError("Need positive durations")
    n = len(x)
    return x[ceil(9 * n / 10) - 1] / x[ceil(n / 10) - 1]


def clocks(obs, mask):
    fixed = [b for b, *_ in obs if b.token == trial.PROBE]
    durations = [sum(b.elapsed[mask]) for b in fixed]
    wall = sum(o[2] for o in obs)
    cpu = sum(o[3] for o in obs)
    values = [sum(y) for b, *_ in obs for y in b.elapsed.values()]
    return {
        "n": len(fixed),
        "rows": len(obs),
        "calls": len(values),
        "kernel_ns": sum(values),
        "wall_ns": wall,
        "thread_ns": cpu,
        "invalid": sum(not ok for b, *_ in obs for ok in b.valid.values()),
        "invalid_probes": sum(not ok for b in fixed for ok in b.valid.values()),
        "p90_over_p10": span(durations),
        "maximum_ratio": max(durations) / min(durations),
        "probe_median_ns": median(durations),
        "probe_middle_ns": [b.elapsed[mask][1] for b in fixed],
    }


def audit(case, guards, periods):
    mask = case["choices"][-1]
    n = len(case["original"])
    result = {
        "index": case["index"],
        "n": n,
        "mask": mask,
        "order": case["periods"],
        "clock": {k: clocks(v, mask) for k, v in periods.items()},
        "guard_calls": len(trial.source.rt.EDGES) * len(case["arms"]),
        "failed_guards": sorted(a for a, check in guards.items() if not check),
    }
    for label, names in VISITS.items():
        sample = {}
        for name in names:
            data = [b for b, *_ in periods[name] if b.token != trial.PROBE]
            sample[name] = ballot_groups(case, guards, data, label)
        result[label] = sample
    if case["index"] == 27:
        if case["ops"] != [1, 3, 5] or mask != 2:
            raise ValueError("Wrong linked pipeline for the documented case")
        blur = {}
        for name, batch in periods.items():
            cap = case["limits"][1]
            sample = {}
            for source in ("short", "long", "probe"):
                ns = [
                    b.elapsed[mask][1]
                    for b, *_ in batch
                    if (
                        "probe"
                        if b.token == trial.PROBE
                        else ("short" if b.token in case["original"] else "long")
                    )
                    == source
                ]
                sample[source] = {
                    "observations": len(ns),
                    "timely": sum(x <= cap for x in ns),
                    "median_ms": median(ns) / 1e6,
                }
            blur[name] = sample
        result["blur"] = blur
    return result


def outcomes(rows, label, name):
    periods = [r[label][name] for r in rows]
    gaps = [p["gap"] for p in periods]
    return {
        "mean_pp": sum(gaps) / (26 * len(gaps)),
        "median_pp": median(gaps) / 26,
        "both": sum(x["confirm"] and x["held"] for x in periods),
        "confirmed": sum(x["confirm"] for x in periods),
        "only_confirmation": sum(x["confirm"] and not x["held"] for x in periods),
        "only_held": sum(not x["confirm"] and x["held"] for x in periods),
        "neither": sum(not x["confirm"] and not x["held"] for x in periods),
    }


def contrast(rows, a, b, label):
    deltas = [r[label][a]["gap"] - r[label][b]["gap"] for r in rows]
    return deltas, {
        "mean_pp": sum(deltas) / (26 * len(deltas)),
        "median_pp": median(deltas) / 26,
        "mean_absolute_pp": sum(map(abs, deltas)) / (26 * len(deltas)),
        "smaller": sum(x > 0 for x in deltas),
        "larger": sum(x < 0 for x in deltas),
        "equal": deltas.count(0),
    }


def summarize(rows):
    deltas, contrast1 = contrast(rows, "historical", "mixed", "original")
    within = [item for r in rows for item in r["clock"].values()]
    between = []
    for r in rows:
        centers = [v["probe_median_ns"] for v in r["clock"].values()]
        between.append(max(centers) / min(centers))
    return {
        "cases": len(rows),
        "primary": {**contrast1, **swap(deltas)},
        "secondary": {
            "reference": contrast(rows, "random", "mixed", "reference")[1],
            "repeat": contrast(rows, "mixed", "repeat", "original")[1],
            "reference_repeat": contrast(rows, "mixed", "repeat", "reference")[1],
        },
        "results": {
            label: {name: outcomes(rows, label, name) for name in periods}
            for label, periods in VISITS.items()
        },
        "clock": {
            **{
                key: sum(x[key] for x in within)
                for key in (
                    "rows",
                    "calls",
                    "kernel_ns",
                    "wall_ns",
                    "thread_ns",
                    "invalid",
                    "invalid_probes",
                )
            },
            "probes": sum(x["n"] for x in within),
            "probe_calls": sum(
                x["n"] * (1 << r["mask"].bit_count()) for r in rows for x in r["clock"].values()
            ),
            "guards": sum(x["guard_calls"] for x in rows),
            "guard_failures": sum(len(x["failed_guards"]) for x in rows),
            "p90_over_p10": median(x["p90_over_p10"] for x in within),
            "p90_over_p10_above_1_5": sum(x["p90_over_p10"] > 1.5 for x in within),
            "maximum_ratio": median(x["maximum_ratio"] for x in within),
            "between_ratio": median(between),
            "between_above_1_5": sum(x > 1.5 for x in between),
        },
        "example": next(r for r in rows if r["index"] == 27),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/interleaving"))
    cli.add_argument("--physical", type=Path, default=Path("results/physical"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    rows = [audit(*row) for row in trial.stream(args.out, args.physical)]
    doc = {"summary": summarize(rows), "rows": rows}
    target = args.out / "study.json"
    if args.verify:
        if json.loads(target.read_text()) != doc:
            raise ValueError("Different interleaving results")
    else:
        with target.open("x") as f:
            json.dump(doc, f, indent=2, allow_nan=False)
            f.write("\n")
    summary = doc["summary"]
    for key in ("primary", "secondary", "results", "clock"):
        print(key, summary[key])


if __name__ == "__main__":
    main()
