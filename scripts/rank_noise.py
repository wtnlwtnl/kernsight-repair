"""Exact null counts and a serial-dependence check, separate from release experiments."""

from __future__ import annotations

import argparse
import json
import math
from fractions import Fraction
from pathlib import Path

import numpy as np

from kernsight import rank_alarm as ra
from kernsight import rank_null

SEED = 340116
N = 20_000
RHO = (0.0, 0.3, 0.6, 0.9)
SCALE = (0.1, 0.4)


def exact():
    out = {}
    for name, patterns, bound in [
        ("strict", (ra.A,), ra.single_bound(ra.A)),
        ("trim", (ra.B,), ra.single_bound(ra.B)),
        ("either", (ra.A, ra.B), ra.union_bound()),
        ("strict_four", ((4, 0),), ra.single_bound((4, 0))),
    ]:
        path = rank_null.counts(patterns)
        ok, total, n = path[-1]
        p = Fraction(total - ok, total)
        if not 0 < p <= bound:
            raise ValueError("Wrong null probability")
        out[name] = {"probability": str(p), "bound": str(bound), "states": n, "trajectory": path}
    return out


def signals(x):
    """Boolean crossings at each prefix. The last axis lists job then stage channels."""
    warm = ra.WARM
    if x.ndim != 3 or x.shape[1:] != (warm + ra.HORIZON, 4) or not np.all(np.isfinite(x) & (x > 0)):
        raise ValueError("Expected a positive N by 40 by 4 time array")
    baseline = np.median(x[:, :warm, 1:], axis=1)
    ratios = x / np.column_stack((baseline.sum(1), baseline))[:, None, :]
    old = ratios[:, :warm]
    dev = np.median(abs(old - np.median(old, axis=1, keepdims=True)), axis=1)
    thresholds = np.maximum([1.25, 1.5, 1.5, 1.5], 1 + 4 * 1.4826 * dev)
    above = ratios[:, warm:] / thresholds[:, None, :] > 1
    two = np.zeros_like(above)
    two[:, 1:] = above[:, :-1] & above[:, 1:]
    three = np.zeros_like(above)
    three[:, 2:] = two[:, 2:] & above[:, :-2]
    top = np.maximum.accumulate(x, axis=1)
    runner = np.maximum.accumulate(np.minimum(top[:, :-1], x[:, 1:]), axis=1)
    strict = np.zeros_like(above)
    trimmed = np.zeros_like(above)
    fixed = np.zeros_like(above)
    for i in range(2, ra.HORIZON):
        j = i + warm
        low = x[:, j - 2 : j + 1].min(axis=1)
        strict[:, i] = low > top[:, j - 3]
        if i >= 3:
            low = np.minimum(low, x[:, j - 3])
            trimmed[:, i] = low > runner[:, j - 5]
            fixed[:, i] = low > top[:, warm - 1]
    raw = strict | trimmed
    return {
        k: v.any(axis=2)
        for k, v in {
            "two": two,
            "three": three,
            "strict": strict & two,
            "trim": trimmed & two,
            "fixed": fixed & two,
            "rank_only": raw,
            "rank": raw & two,
        }.items()
    }


def wilson(yes, n):
    z = 1.959963984540054
    center = (yes + z * z / 2) / (n + z * z)
    step = z * math.sqrt(yes * (1 - yes / n) + z * z / 4) / (n + z * z)
    return [max(0.0, center - step), min(1.0, center + step)]


def simulate(rng, n, scale, rho):
    tally = dict.fromkeys(ra.SIGNALS, 0)
    for i in range(0, n, 1000):
        data = rng.standard_normal((min(n - i, 1000), 40, 3))
        factor = math.sqrt(1 - rho * rho)
        for t in range(1, 40):
            data[:, t, :] = data[:, t - 1, :] * rho + factor * data[:, t, :]
        stage = np.exp(scale * data)
        series = np.concatenate((stage.sum(axis=2, keepdims=True), stage), axis=2)
        for method, marked in signals(series).items():
            tally[method] += int(marked.any(axis=1).sum())
    return {
        "scale": scale,
        "rho": rho,
        "n": n,
        "alarms": {k: {"yes": v, "wilson": wilson(v, n)} for k, v in tally.items()},
    }


def study():
    rng = np.random.Generator(np.random.PCG64(SEED))
    return {
        "seed": SEED,
        "exact": exact(),
        "settings": [simulate(rng, N, s, rho) for s in SCALE for rho in RHO],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/rank"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = study()
    args.out.mkdir(exist_ok=True, parents=True)
    dest = args.out / "noise.json"
    if args.verify:
        if json.loads(dest.read_text()) != json.loads(json.dumps(result)):
            raise ValueError("Changed null study")
    else:
        with dest.open("x") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
    for setting in result["settings"]:
        print(setting["scale"], setting["rho"], *[setting["alarms"][k]["yes"] for k in ra.SIGNALS])
