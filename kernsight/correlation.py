"""Right-endpoint online chart adapted from RIO-CPD (Deng et al., CIKM 2025).

For short monitoring episodes with an initial reference. O(t*d*d) state
at t windows of d channels. Unlike a scalar CUSUM the radius is updated
by scanning all earlier windows around each new center.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Iterable, Sequence

import numpy as np

METHODS = ("cholesky", "euclidean")
SHRINK = 1e-8


def matrix(window):
    """Pearson correlations, with a declared convention for constant columns."""
    x = np.asarray(window, dtype=float)
    if x.ndim != 2 or min(x.shape) < 2 or not np.isfinite(x).all():
        raise ValueError("Need a finite matrix with rows as arrivals and columns as stages")
    # Subtract a common row first so a column of identical decimals centers to exact zero.
    centered = x - x[0]
    centered -= centered.mean(axis=0)
    norms = np.linalg.norm(centered, axis=0)
    if not np.isfinite(norms).all():
        raise ValueError("Inputs outside the numerical range of the chart")
    y = np.divide(centered, norms, out=np.zeros_like(x), where=norms != 0)
    gram = (1 - SHRINK) * (y.T @ y)
    np.fill_diagonal(gram, 1.0)
    return gram, int(np.sum(norms == 0))


def coordinates(corr, method):
    """Embed an SPD matrix isometrically for a selected distance."""
    if method == "cholesky":
        lower = np.linalg.cholesky(corr)
        below = lower[np.tril_indices_from(lower, k=-1)]
        return np.concatenate((below, np.log(lower.diagonal())))
    if method == "euclidean":
        values, vectors = np.linalg.eigh(corr)
        if not np.all(values > 0):
            raise ValueError("Expected a positive definite matrix")
        return ((vectors * np.log(values)) @ vectors.T).ravel()
    raise ValueError("Choose cholesky or euclidean")


class Online:
    """Update on one row. A zero-based alarm position is always the arrival time.

    Provide stage ratios, irrespective of past workload size. No aggregate
    column. The threshold is calibrated on separate in-control streams.
    """

    def __init__(self, window=10, method="cholesky", warm=16):
        if (
            type(window) is not int
            or window < 2
            or type(warm) is not int
            or warm < 0
            or method not in METHODS
        ):
            raise ValueError("Invalid window, reference length or distance")
        self.observations = deque(maxlen=window)
        self.points = []
        self.warm = warm
        self.method = method
        self.position = -1
        self.value = 0.0
        self.constants = 0

    def add(self, row: Sequence[float]) -> float | None:
        x = np.asarray(row, dtype=float)
        if (
            x.ndim != 1
            or x.size < 2
            or (self.observations and x.shape != self.observations[0].shape)
            or not np.isfinite(x).all()
        ):
            raise ValueError("Expected one finite measurement per channel")
        self.position += 1
        self.observations.append(x.copy())
        if len(self.observations) < self.observations.maxlen:
            return None
        corr, n = matrix(self.observations)
        self.constants += n
        z = coordinates(corr, self.method)
        active = self.position >= self.warm and bool(self.points)
        if active:
            history = np.stack(self.points)
            center = history.mean(axis=0)
            radius = np.linalg.norm(history - center, axis=1).max()
            distance = np.linalg.norm(z - center)
            self.value = max(0.0, self.value + float(distance - radius))
        self.points.append(z)
        return self.value if active else None

    def first(self, rows: Iterable[Sequence[float]], cutoff: float) -> int | None:
        """Consume only through the first threshold crossing in this batch."""
        if not math.isfinite(cutoff) or cutoff < 0:
            raise ValueError("The threshold must be finite and nonnegative")
        for x in rows:
            score = self.add(x)
            if score is not None and score > cutoff:
                return self.position
        return None


def cutoff(maxima: Iterable[float], percentile=95) -> float:
    """Upper order statistic. One maximum per independent calibration episode."""
    scores = sorted(maxima)
    if type(percentile) is not int or not 0 < percentile < 100:
        raise ValueError("Use an integer percentile in (0,100)")
    rank = math.ceil((len(scores) + 1) * percentile / 100)
    if rank > len(scores) or not all(math.isfinite(x) and x >= 0 for x in scores):
        raise ValueError("Need sufficient finite, nonnegative calibration maxima")
    return float(scores[rank - 1])
