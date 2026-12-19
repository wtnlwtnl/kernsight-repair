"""First-alarm evaluation for continuous, multi-candidate streams."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .metrics import first_hits


@dataclass(frozen=True)
class Labels:
    start: np.ndarray
    end: np.ndarray
    roots: tuple[tuple[str, ...], ...]

    def __post_init__(self):
        if len(self.start) != len(self.roots) or not all(self.roots):
            raise ValueError("Each event needs at least one root")
        first_hits(self.start, self.end, [])


def alerts(score, threshold, active=None, interval=3, segments=None):
    """Emit on entering a high run. Apply a refractory interval between alarms."""
    x = np.asarray(score)
    if x.ndim != 2 or interval < 1 or np.isnan(x).any():
        raise ValueError("Required shape is time x candidate with no NaN scores")
    high = np.max(x, axis=1) > threshold
    if active is not None:
        high &= np.asarray(active, bool)
    reset = np.r_[True, np.zeros(len(high) - 1, bool)]
    if segments is not None:
        reset[1:] = segments[1:] != segments[:-1]
    ix = np.flatnonzero(high & (reset | ~np.r_[False, high[:-1]]))
    out = []
    for i in ix:
        if (
            not out
            or i - out[-1] >= interval
            or (segments is not None and segments[i] != segments[out[-1]])
        ):
            out.append(i)
    return np.asarray(out, dtype=int)


def hit_credit(names, scores, truth, k=1):
    """Credit the expected hit under uniform tie breaking. At most one hit per event."""
    if k < 1 or len(names) != len(scores) or len(set(names)) != len(names) or not len(names):
        raise ValueError("Invalid candidate set")
    right = np.isin(names, truth)
    if not right.any():
        return 0.0
    vals = np.asarray(scores)
    top = vals[right].max()
    before = int((vals > top).sum())
    ties = vals == top
    num = int(ties.sum())
    good = int((ties & right).sum())
    slots = max(0, min(num, k - before))
    return 1 - math.comb(num - good, slots) / math.comb(num, slots)


def choose_threshold(times, values, labels, active=None, *, segments=None):
    """Validation only. Selection uses detection F1, independent of root labels."""
    scores = values.max(axis=1)
    if active is not None:
        scores = scores[active]
    scores = scores[np.isfinite(scores)]
    if not len(scores) or not len(labels.start):
        raise ValueError("Need validation scores and events")
    best = (-1.0, 0.0)
    for th in np.unique(np.quantile(scores, np.linspace(0, 1, 100))):
        alarm = alerts(values, th, active, segments=segments)
        hit, _ = first_hits(labels.start, labels.end, times[alarm])
        f = 2 * len(hit) / (len(alarm) + len(labels.start))
        best = max(best, (float(f), float(th)))
    return best[1]


def evaluate(times, names, values, labels, threshold, active=None, *, segments=None):
    times = np.asarray(times)
    if len(times) != len(values) or np.any(np.diff(times) <= 0):
        raise ValueError("Timestamps must be strictly increasing")
    a = alerts(values, threshold, active, segments=segments)
    i, j = first_hits(labels.start, labels.end, times[a])
    d = times[a[j]] - labels.start[i]
    n = len(labels.start)
    counts = {
        "events": n,
        "alarms": len(a),
        "hits": len(i),
        "f1": 2 * len(i) / max(1, len(a) + n),
        "precision": len(i) / max(1, len(a)),
        "recall": len(i) / max(1, n),
        "threshold": float(threshold),
        "median_delay_s": float(np.median(d)) if len(d) else None,
    }
    cases = [{"start": float(t), "alarm": None, "right1": 0.0, "right3": 0.0} for t in labels.start]
    for ix, ad in zip(i, a[j]):
        cases[ix]["alarm"] = float(times[ad])
        for k in (1, 3):
            cases[ix][f"right{k}"] = hit_credit(names, values[ad], labels.roots[ix], k)
    for k in (1, 3):
        correct = sum(case[f"right{k}"] for case in cases)
        counts[f"correct{k}"] = correct
        counts[f"yield{k}"] = correct / n if n else None
        counts[f"hit{k}"] = correct / len(i) if len(i) else None
    return counts, cases
