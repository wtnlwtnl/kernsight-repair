"""Rank report sections using only server clocks and completed local waits."""

from __future__ import annotations

import statistics
from dataclasses import dataclass

import numpy as np

from .jobs import WARM
from .propagation import covered

METHODS = ("inclusive", "exclusive", "sum", "relative", "cpu")


@dataclass(frozen=True)
class RootTarget:
    """A job can have multiple spans. The release contract concerns the root."""

    limits: tuple[float, ...]

    def __post_init__(self):
        if not self.limits or not all(0 < x < np.inf for x in self.limits):
            raise ValueError("Expected positive reference times")

    def timely(self, control, arm):
        if len(arm) != len(self.limits) or len(control) != len(arm):
            raise ValueError("Change in monitored span count")
        return arm[0] * 100 < control[0] * 80 and arm[0] <= self.limits[0]


def crossings(roots):
    """First sustained aggregate crossing on one invocation per request."""
    if len(roots) < WARM + 2:
        return None
    x = np.asarray(roots, float)
    if x.ndim != 1 or not np.isfinite(x).all() or not (x > 0).all():
        raise ValueError("Expected positive durations")
    ratio = x / np.median(x[:WARM])
    warm = ratio[:WARM]
    level = max(1.25, 1 + 4 * 1.4826 * np.median(np.abs(warm - np.median(warm))))
    high = ratio > level
    high[:WARM] = False
    pairs = np.flatnonzero(high[:-1] & high[1:])
    return int(pairs[0] + 1) if len(pairs) else None


def features(traces):
    """One list per request, one (duration, CPU, client intervals) per node."""
    if not traces or not traces[0]:
        raise ValueError("No complete requests")
    size = len(traces[0])
    cpu = []
    wall = []
    beginnings = []
    ends = []
    ids = []
    total = []
    for request in traces:
        if len(request) != size:
            raise ValueError("Missing or extra service")
        for elapsed, own, intervals in request:
            if type(elapsed) is not int or type(own) is not int or min(elapsed, own) < 1:
                raise ValueError("Bad timing")
            ns = 0
            for a, b in intervals:
                if type(a) is not int or type(b) is not int or not 0 <= a < b <= elapsed:
                    raise ValueError("A wait must lie inside its own server interval")
                beginnings.append(a)
                ends.append(b)
                ids.append(len(wall))
                ns += b - a
            total.append(ns)
            wall.append(elapsed)
            cpu.append(own)
    union = covered(beginnings, ends, ids, len(wall))
    inclusive = np.reshape(wall, (-1, size))
    sums = np.reshape(total, (-1, size))
    exclusive = inclusive - union.reshape(inclusive.shape)
    return {
        "inclusive": inclusive,
        "exclusive": exclusive,
        "relative": inclusive,
        "sum": np.maximum(0, inclusive - sums),
        "cpu": np.reshape(cpu, (-1, size)),
    }


def shortlist(traces):
    if crossings([r[0][0] for r in traces]) != len(traces) - 1:
        raise ValueError("Stop at the first sustained crossing")
    measures = features(traces)
    orders = {}
    margins = {}
    for name in METHODS:
        values = measures[name]
        ref = np.median(values[:WARM], axis=0)
        z = (values[-2:] - ref).min(axis=0)
        if name == "relative":
            z = z / ref
        orders[name] = tuple(int(k) for k in np.argsort(-z, kind="stable")[:3])
        margins[name] = z.tolist()
    limits = tuple(
        1.5 * statistics.median(col) for col in zip(*measures["inclusive"][:WARM], strict=True)
    )
    return RootTarget(limits), orders, margins
