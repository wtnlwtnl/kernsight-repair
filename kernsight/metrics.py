"""Evaluation is kept outside the feature and decision modules."""

from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike


def harmonic(p: float, r: float) -> float:
    return 2 * p * r / (p + r) if p + r else 0.0


def first_hits(
    starts: ArrayLike, ends: ArrayLike, alarms: ArrayLike
) -> tuple[np.ndarray, np.ndarray]:
    """One credit per true event for its earliest in-span alarm, all on one host.

    Return corresponding indices into intervals and alarms. All arguments are
    sorted in time. Adjacent time intervals are inclusive and may not overlap.
    An alarm that starts before the event never counts as a hit.
    """
    a, b, t = [np.asarray(x) for x in (starts, ends, alarms)]
    if any(x.ndim != 1 or not np.isfinite(x).all() for x in (a, b, t)):
        raise ValueError("Expected finite vectors")
    if len(a) != len(b) or np.any(a > b) or np.any(a[1:] <= b[:-1]) or np.any(t[1:] < t[:-1]):
        raise ValueError("Expected sorted disjoint intervals and sorted alarms")
    j = np.searchsorted(t, a)
    i = np.flatnonzero(j < len(t))
    i = i[t[j[i]] <= b[i]]
    return i, j[i]


def paired_bootstrap(
    a: ArrayLike,
    b: ArrayLike,
    groups: ArrayLike,
    *,
    reps: int = 5000,
    seed: int = 782,
) -> dict:
    """Interval for per-event difference of two yields with paired cluster resampling."""
    x, y, g = np.asarray(a, float), np.asarray(b, float), np.asarray(groups)
    if x.ndim != 1 or x.shape != y.shape or x.shape != g.shape or not len(x) or reps < 1:
        raise ValueError("Expected nonempty aligned vectors")
    if not np.isfinite(x - y).all():
        raise ValueError("Missing outcomes must be accounted for explicitly")
    ids, inverse = np.unique(g, return_inverse=True)
    totals = np.bincount(inverse, weights=x - y)
    counts = np.bincount(inverse)
    rng = np.random.default_rng(seed)
    all_d = []
    for start in range(0, reps, 250):
        choice = rng.integers(len(ids), size=(min(250, reps - start), len(ids)))
        all_d.extend(totals[choice].sum(axis=1) / counts[choice].sum(axis=1))
    return {
        "delta": float(np.mean(x - y)),
        "ci95": np.quantile(all_d, [0.025, 0.975]).tolist(),
        "clusters": len(ids),
        "replicates": reps,
        "seed": seed,
    }
