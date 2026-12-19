"""Causal latency charts for short serial-job streams with warm measurements."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .contrast import contrast
from .jobs import GATE, WARM, Observation

CHARTS = ("point", "ewma", "cusum", "scan", "two", "contract")
CHANNELS = ("aggregate", "combined")
RANKERS = ("time", "excess", "contrast", "ratio", "adjusted", "projection")


def suffix_scan(z):
    """Known-baseline, positive-shift Gaussian scan in standardized units.

    Returns sqrt(2 log GLR) for each prefix and channel. O(T^2) reference
    implementation for T <= 24 in the study. No functional pruning.
    """
    z = np.asarray(z, float)
    if z.ndim != 2 or not np.isfinite(z).all():
        raise ValueError("Finite standardized channels required")
    stat = np.empty_like(z)
    for t in range(1, len(z) + 1):
        sums = z[:t][::-1].cumsum(axis=0)
        a = sums / np.sqrt(np.arange(1, t + 1))[:, None]
        stat[t - 1] = np.maximum(0, a.max(axis=0))
    return stat


def scores(raw):
    ratios = np.asarray(raw, float)
    if (
        ratios.ndim != 2
        or len(ratios) <= WARM
        or not np.isfinite(ratios).all()
        or not (ratios > 0).all()
    ):
        raise ValueError("Need a warm reference and at least one positive observation")
    med = np.median(ratios[:WARM], axis=0)
    thresholds = np.maximum(
        np.r_[1.25, np.full(len(med) - 1, 1.5)],
        1 + 4 * 1.4826 * np.median(np.abs(ratios[:WARM] - med), axis=0),
    )
    log = np.log(ratios)
    center = np.median(log[:WARM], axis=0)
    spread = np.maximum(np.log(1.05), 1.4826 * np.median(np.abs(log[:WARM] - center), axis=0))
    z = (log[WARM:] - center) / spread
    charts = {"point": z, "scan": suffix_scan(z)}
    ma = np.zeros(z.shape[1])
    cs = np.zeros(z.shape[1])
    charts["ewma"] = np.empty_like(z)
    charts["cusum"] = np.empty_like(z)
    for i, value in enumerate(z):
        ma = 0.7 * ma + 0.3 * value
        cs = np.maximum(0, cs + value - 0.5)
        charts["ewma"][i] = ma
        charts["cusum"][i] = cs
    for key, x in [("two", z), ("contract", ratios[WARM:] / thresholds)]:
        values = np.full_like(x, -np.inf)
        values[1:] = np.minimum(x[1:], x[:-1])
        charts[key] = values
    return charts


@dataclass
class Stream:
    times: np.ndarray
    expected: np.ndarray
    charts: dict[str, np.ndarray]

    @classmethod
    def from_records(cls, history: Sequence[Observation]):
        times = np.asarray([r.durations for r in history], float)
        count = np.asarray([r.calls for r in history], float)
        if not len(history) > WARM:
            raise ValueError("No post-warm observations")
        expected = np.median(times[:WARM] / count[:WARM], axis=0) * count
        ratios = np.column_stack([times.sum(1) / expected.sum(1), times / expected])
        return cls(times, expected, scores(ratios))

    def chart(self, channels, rule):
        if channels not in CHANNELS or rule not in CHARTS:
            raise ValueError("Unknown channel set or chart")
        x = self.charts[rule]
        return x[:, 0] if channels == "aggregate" else x.max(axis=1)

    def first(self, channels, rule, cutoff):
        if not math.isfinite(cutoff):
            raise ValueError("Fixed finite cutoff required")
        alarms = np.flatnonzero(self.chart(channels, rule) > cutoff)
        return WARM + int(alarms[0]) if len(alarms) else None

    def rank(self, t, method="projection"):
        if not WARM <= t < len(self.times) or method not in RANKERS:
            raise ValueError("Invalid alarm or ranker")
        window = self.times[t - 1 : t + 1]
        base = self.expected[t - 1 : t + 1]
        if method == "time":
            score = window.mean(0)
        elif method == "excess":
            score = window.mean(0) - np.median(self.times[:WARM], axis=0)
        elif method == "ratio":
            score = window[-1] / base[-1]
        elif method == "adjusted":
            score = window[-1] - base[-1]
        elif method == "contrast":
            score = contrast(
                self.times[: t + 1], history=WARM, horizons=(1, 2, 3), floor=0.05
            ).persistence[t]
        else:
            total = window.sum(1)
            gap = np.maximum(GATE.gain * total, total - 1.5 * base.sum(1))
            score = ((window - base) / gap[:, None]).min(0)
        return tuple(int(i) for i in np.argsort(-score, kind="stable"))


def calibration(streams: Sequence[Stream], percent: int):
    """An upper order statistic of the complete in-control chart maximum."""
    if not isinstance(percent, int) or not 0 < percent < 100:
        raise ValueError("Use a percentile in (0,100)")
    k = math.ceil(percent * (len(streams) + 1) / 100)
    if k > len(streams):
        raise ValueError("Insufficient calibration streams")
    return {
        group: {
            chart: float(sorted(s.chart(group, chart).max() for s in streams)[k - 1])
            for chart in CHARTS
        }
        for group in CHANNELS
    }
