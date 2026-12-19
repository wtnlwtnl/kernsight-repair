"""Past-only score functions shared by traces and live replay.

Rows correspond to the time a decision can be issued. No full-stream
standardization, backward filling, or boundary labels are used.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray


@dataclass(frozen=True)
class Contrasts:
    z: NDArray
    persistence: NDArray
    magnitude: NDArray
    change: NDArray


def contrast(
    values: ArrayLike,
    *,
    history: int = 36,
    horizons: Sequence[int] = (1, 3, 6),
    floor: float = 0.005,
    absolute_floor: float = 0.0,
) -> Contrasts:
    """Compare each trailing interval with its own disjoint, preceding history.

    z[t,m,h] tests the shift of channel m if its change began h-1 steps ago.
    The common signed part across these hypotheses is the persistence margin.
    An empty reference has zero evidence. Prior missing observations are carried
    forward and a channel absent at the start is neutral until first observed.
    """
    x = np.asarray(values, dtype=np.float64)
    if x.ndim != 2 or len(x) == 0 or x.shape[1] == 0:
        raise ValueError("Expected a nonempty time x channel matrix")
    if (
        history < 2
        or not horizons
        or any(h < 1 for h in horizons)
        or not (0 <= floor < 1)
        or not np.isfinite(absolute_floor)
        or absolute_floor < 0
    ):
        raise ValueError("Invalid history, horizon or scale floor")
    if not np.isfinite(x).all():
        x = pd.DataFrame(x).replace([np.inf, -np.inf], np.nan).ffill().to_numpy()
    finite = np.isfinite(x)
    x = np.where(finite, x, 0.0)

    # Prefix arrays keep the cost independent of history length.
    def prefix(a):
        return np.vstack([np.zeros((1, a.shape[1])), np.cumsum(a, axis=0, dtype=np.float64)])

    sums, squares, counts = prefix(x), prefix(x * x), prefix(finite)
    right = np.arange(len(x)) + 1
    shifts = []
    for h in horizons:
        split = np.maximum(right - h, 0)
        left = np.maximum(split - history, 0)
        n0, n1 = counts[split] - counts[left], counts[right] - counts[split]
        mean = (sums[split] - sums[left]) / np.maximum(n0, 1)
        new = (sums[right] - sums[split]) / np.maximum(n1, 1)
        var = (squares[split] - squares[left]) / np.maximum(n0, 1) - mean**2
        sd = np.sqrt(np.maximum(var, 0))
        scale = sd + floor * np.abs(mean) + absolute_floor
        z = np.divide(new - mean, np.maximum(scale, 1e-8))
        shifts.append(np.where((n0 >= 2) & (n1 == h), np.clip(z, -1e4, 1e4), 0))
    z = np.stack(shifts, axis=2)
    stable = np.maximum(0, z.min(axis=-1)) + np.minimum(0, z.max(axis=-1))
    return Contrasts(
        z.astype("f"),
        stable.astype("f"),
        np.abs(z).max(axis=-1).astype("f"),
        (z[..., 0] - z[..., -1]).astype("f"),
    )


def log_signed(x: NDArray) -> NDArray:
    return np.sign(x) * np.log1p(np.abs(x))


def consecutive(scores: ArrayLike, width: int) -> NDArray:
    """A causal run of scores above t is equivalent to this minimum exceeding t."""
    y = np.asarray(scores, dtype=float)
    if y.ndim != 1 or width < 1:
        raise ValueError("Expected a vector and a positive width")
    if len(y) < width:
        return np.full(y.shape, -np.inf)
    return np.r_[
        np.full(width - 1, -np.inf), np.lib.stride_tricks.sliding_window_view(y, width).min(1)
    ]


def prefix_threshold(maxima: ArrayLike, alpha: float) -> float:
    """Upper order statistic for a strictly-greater-than alarm rule.

    The random unit is a recording, not a timestamp. A displaced target
    population need not satisfy the nominal false-alert rate.
    """
    scores = np.asarray(maxima, dtype=float)
    if not 0 < alpha < 1 or scores.ndim != 1 or not np.isfinite(scores).all():
        raise ValueError("Invalid calibration scores or alpha")
    rank = int(np.ceil((len(scores) + 1) * (1 - alpha)))
    if rank > len(scores):
        return float("inf")
    return float(np.partition(scores, rank - 1)[rank - 1])


def signed_cusum(values: ArrayLike, warm: int, drift: float = 0.5) -> NDArray:
    """Two-sided Page CUSUM with fixed reference location and scale."""
    x = np.asarray(values, dtype=float)
    if x.ndim != 2 or not 2 <= warm <= len(x) or not np.isfinite(x).all():
        raise ValueError("Invalid CUSUM input")
    mean = x[:warm].mean(0)
    scale = np.maximum(x[:warm].std(0) + 0.005 * np.abs(mean), 1e-8)
    z = np.clip((x - mean) / scale, -50, 50)
    out = np.zeros_like(z)
    for side in (-1, 1):
        cumul = np.cumsum(side * z[warm:] - drift, axis=0)
        out[warm:] = np.maximum(
            out[warm:], cumul - np.minimum(0, np.minimum.accumulate(cumul, axis=0))
        )
    return out
