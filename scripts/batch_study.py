"""Batch error and yield on four populations with known truth and fixed rosters."""

from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path

import numpy as np

from kernsight import batch

if __package__:
    from . import batch_law as law
else:
    import batch_law as law

SEED = 711942
REPEATS = 200000


def sample(doc, seed, repeats):
    """Exact sparse Bernoulli sampling up to PRNG and floating-point precision."""
    rng = np.random.Generator(np.random.PCG64(seed))
    rows = doc["entries"]
    m = len(rows)
    if m > np.iinfo(np.int16).max or len({key for key, _ in rows}) != m:
        raise ValueError("Repeated entry or counter overflow")
    cells = [
        (n, k, t)
        for n in sorted({n for _, r in rows for n, _, _, _ in r})
        for k in range(n // 2 + 1, n + 1)
        for t in (False, True)
    ]
    pos = {x: i for i, x in enumerate(cells)}
    data = np.zeros((len(cells), repeats), dtype=np.int16)
    for _, outcomes in rows:
        if not outcomes:
            continue
        numbers = [x[3] for x in outcomes]
        total = sum(numbers)
        rng_size = rng.binomial(repeats, total / doc["denominator"])
        if not rng_size:
            continue
        # Given its count, each subset of replicate indices is equally
        # likely. The same contrast cannot return twice in one replicate.
        ids = rng.choice(repeats, rng_size, replace=False)
        values = np.array([pos[n, k, truth] for n, k, truth, _ in outcomes], dtype=np.int64)
        if len(numbers) == 1:
            data[values[0], ids] += 1
        else:
            types = rng.choice(values, rng_size, p=np.array(numbers, dtype=float) / total)
            data[types, ids] += 1
    return cells, data


def selection(cells, data, m, method):
    """Group equal size requirements and compute the same step-up result by columns."""
    groups = {}
    for i, (n, k, truth) in enumerate(cells):
        need = batch.table(m, n, "iid", 1, method)[k]
        if need <= m:
            groups.setdefault(need, []).append((i, truth))
    selected = np.zeros(data.shape[1], dtype=np.int64)
    false = np.zeros_like(selected)
    count = np.zeros_like(selected)
    bad = np.zeros_like(selected)
    for r, group in sorted(groups.items()):
        for i, truth in group:
            count += data[i]
            if not truth:
                bad += data[i]
        update = count >= r
        selected[update] = count[update]
        false[update] = bad[update]
    return selected, false


def statistics(issued, bad):
    metrics = {
        "true": issued - bad,
        "false": bad,
        "silent": issued == 0,
        "any_error": bad > 0,
        "false_fraction": bad / np.maximum(issued, 1),
    }
    return {
        key: {
            "mean": round(float(np.mean(x)), 10),
            "se": round(float(np.std(x, ddof=1) / math.sqrt(len(x))), 10),
        }
        for key, x in metrics.items()
    }


def fixed(doc, method):
    """Poisson-binomial recursion carrying probability and first false-count moment."""
    if method not in ("point", "bonferroni"):
        raise ValueError("Expected a fixed cutoff")
    m = len(doc["entries"])
    mass = np.array([1.0])
    error = np.array([0.0])
    expected_bad = expected_good = 0.0
    no_error = 1.0
    for _, row in doc["entries"]:
        positive = negative = 0
        for n, k, correct, count in row:
            if batch.table(m, n, "iid", 1, method)[k] == 1:
                if correct:
                    positive += count
                else:
                    negative += count
        if positive + negative == 0:
            continue
        p = (positive + negative) / doc["denominator"]
        q = negative / doc["denominator"]
        expected_good += positive / doc["denominator"]
        expected_bad += q
        no_error *= 1.0 - q
        new = np.zeros(len(error) + 1)
        new[:-1] = error * (1 - p)
        new[1:] += error * p + mass * q
        error = new
        mass = np.convolve(mass, [1 - p, p])
    if abs(mass.sum() - 1) > 1e-10 or abs(error.sum() - expected_bad) > 1e-10:
        raise ArithmeticError("Lost probability in recurrence")
    return {
        "true": expected_good,
        "false": expected_bad,
        "silent": float(mass[0]),
        "any_error": 1 - no_error,
        "false_fraction": float(np.sum(error[1:] / np.arange(1, len(error)))),
    }


def simulation(doc, seed, *, repeats=REPEATS):
    m = len(doc["entries"])
    cells, data = sample(doc, seed, repeats)
    out = {}
    for method in batch.METHODS:
        received, bad = selection(cells, data, m, method)
        result = out[method] = {"estimate": statistics(received, bad)}
        if method in ("point", "bonferroni"):
            exact = fixed(doc, method)
            for k, v in exact.items():
                if (
                    abs(v - result["estimate"][k]["mean"])
                    > 8 * result["estimate"][k]["se"] + 20 / repeats
                ):
                    raise ArithmeticError("Sampling check failed")
            result["independent"] = {k: round(v, 10) for k, v in exact.items()}
    return out


def plans(n, m, model, levels):
    t = batch.envelope(n, model, levels)
    out = {}
    for method in batch.METHODS:
        a = batch.table(m, n, model, levels, method)
        bound = batch.cost(m, a, t)
        out[method] = {"cost": str(bound), "sizes": list(a)}
    return {"n": n, "m": m, "model": model, "levels": levels, "numerators": list(t), "methods": out}


def study(out):
    with gzip.open(out / law.ARCHIVE, "rt") as f:
        laws = json.load(f)
    settings = {}
    for j, key in enumerate(law.STRATA):
        if len(laws[key]["entries"]) != 4096:
            raise ValueError("Wrong contrast count")
        info = settings[key] = simulation(laws[key], SEED + j)
        print(
            key,
            [
                (
                    m,
                    *(
                        round(v["estimate"][k]["mean"], 5)
                        for k in ("true", "false", "false_fraction", "silent")
                    ),
                )
                for m, v in info.items()
            ],
            flush=True,
        )
    menus = [plans(n, 4096, "iid", 1) for n in (13, 16, 26)]
    menus.extend(plans(n, 120, "serial", q) for n in (13, 26) for q in (1, 2001))
    return {"strata": settings, "allocations": menus, "seed": SEED, "replicates": REPEATS}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("results/batch"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    data = study(args.out)
    file = args.out / "study.json"
    if args.verify:
        if json.loads(file.read_bytes()) != data:
            raise ValueError("Different roster, allocation or simulation results")
    else:
        with file.open("x") as f:
            json.dump(data, f, indent=2, sort_keys=True, allow_nan=False)
            f.write("\n")
