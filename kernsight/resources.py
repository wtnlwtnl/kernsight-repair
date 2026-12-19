"""A time and output-size target for interventions that are not phase boundaries."""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass


@dataclass(frozen=True)
class EncodingTarget:
    limit: float
    overhead: int | None = 5

    def __post_init__(self):
        if (
            not math.isfinite(self.limit)
            or self.limit <= 0
            or (self.overhead is not None and (type(self.overhead) is not int or self.overhead < 0))
        ):
            raise ValueError("Positive latency limit and a nonnegative integer byte allowance")

    @property
    def limits(self):
        """The same service-level limit applies to any of the three selectable bindings."""
        return (self.limit,) * 3

    def timely(self, control, arm):
        now, baseline = control
        latency, size = arm
        if any(type(v) is not int or v <= 0 for v in (now, baseline, latency, size)):
            raise ValueError("Supply positive integer times and sizes")
        return (
            5 * latency < 4 * now
            and latency <= self.limit
            and (self.overhead is None or 100 * size <= (100 + self.overhead) * baseline)
        )


def onset(samples):
    if len(samples) < 16 or any(type(t) is not int or t <= 0 for t in samples):
        raise ValueError("Need 16 warm observations and positive integer times")
    baseline = statistics.median(samples[:16])
    rates = [t / baseline for t in samples[:16]]
    center = statistics.median(rates)
    threshold = max(1.25, 1 + 4 * 1.4826 * statistics.median(abs(x - center) for x in rates))
    prev = False
    for i in range(16, len(samples)):
        high = samples[i] / baseline > threshold
        if high and prev:
            return i, 1.5 * baseline, threshold
        prev = high
    return None, 1.5 * baseline, threshold
