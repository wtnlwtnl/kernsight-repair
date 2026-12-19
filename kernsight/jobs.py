"""A volume-aware controller for local serial software jobs.

This module is blind to benchmark IDs, function identities and fault labels.
Each column of a timing row is one worker. Its workload counter contains the
number of repeated calls. Candidate decisions act on indices only.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from .contrast import contrast
from .verification import Evidence, Gate, Pair, check

GATE = Gate()
WARM = 16
RANKERS = ("time", "excess", "contrast", "projection")


@dataclass(frozen=True)
class Observation:
    durations: tuple[int, ...]
    calls: tuple[int, ...]

    def __post_init__(self):
        if (
            len(self.durations) != len(self.calls)
            or len(self.calls) < 2
            or not all(np.isfinite(x) and x > 0 for x in (*self.durations, *self.calls))
        ):
            raise ValueError("Positive times and per-worker counts required")


@dataclass(frozen=True)
class Alarm:
    index: int
    order: dict[str, tuple[int, ...]]
    limits: tuple[float, ...]
    threshold: float


def detect(records: Sequence[Observation], *, monitor_components: bool = False) -> Alarm | None:
    """Stop on persistent aggregate excess and optionally on the same worker twice.

    The optional condition detects local regressions hidden by new efficiencies.
    The scalar threshold in the alarm always describes the aggregate monitor.
    """
    if len(records) < WARM + 2:
        return None
    x = np.asarray([v.durations for v in records], float)
    c = np.asarray([v.calls for v in records], float)
    per_call = np.median(x[:WARM] / c[:WARM], axis=0)
    expected = c * per_call
    total = x.sum(1)
    reference = expected.sum(1)
    ratio = total / reference
    warm = ratio[:WARM]
    threshold = max(1.25, 1.0 + 4 * 1.4826 * np.median(np.abs(warm - np.median(warm))))
    high = ratio > threshold
    high[:WARM] = False
    trigger = high[1:] & high[:-1]
    if monitor_components:
        ratios = x / expected
        history = ratios[:WARM]
        mad = np.median(np.abs(history - np.median(history, axis=0)), axis=0)
        above = ratios > np.maximum(1.5, 1.0 + 4 * 1.4826 * mad)
        above[:WARM] = False
        trigger |= (above[1:] & above[:-1]).any(axis=1)
    alarms = np.flatnonzero(trigger) + 1
    if not alarms.size:
        return None
    i = int(alarms[0])
    pair = slice(i - 1, i + 1)
    gap = np.maximum(GATE.gain * total[pair], total[pair] - 1.5 * reference[pair])
    volume_adjusted = (x[pair] - expected[pair]) / gap[:, None]
    raw = x[pair].mean(0)
    methods = {
        "time": raw,
        "excess": raw - np.median(x[:WARM], axis=0),
        "contrast": contrast(x[: i + 1], history=WARM, horizons=(1, 2, 3), floor=0.05).persistence[
            i
        ],
        "projection": volume_adjusted.min(0),
    }
    ranks = {
        method: tuple(int(v) for v in np.argsort(-score, kind="stable"))
        for method, score in methods.items()
    }
    return Alarm(i, ranks, tuple((1.5 * expected[i]).tolist()), float(threshold))


@dataclass(frozen=True)
class Comparison:
    control: tuple[int, ...]
    edited: tuple[int, ...]
    same_result: bool
    edited_first: bool

    def __post_init__(self):
        if (
            not self.control
            or len(self.control) != len(self.edited)
            or not all(np.isfinite(x) and x > 0 for x in (*self.control, *self.edited))
        ):
            raise ValueError("Expected positive aligned worker observations")


@dataclass(frozen=True)
class Assessment:
    total: Evidence
    phase_gain: tuple[float, ...]
    healthy: tuple[bool, ...]

    @property
    def accepted(self):
        return self.total.accepted and all(self.healthy)


def assess(pairs: Sequence[Comparison], limits: Sequence[float]) -> Assessment:
    if not all(len(p.control) == len(limits) for p in pairs):
        raise ValueError("Mismatched limits and worker arrays")
    total = check(
        [Pair(sum(p.control), sum(p.edited), p.same_result, p.edited_first) for p in pairs],
        sum(limits),
        GATE,
    )
    raw = np.asarray([p.control for p in pairs])
    new = np.asarray([p.edited for p in pairs])
    improvements = np.median(1 - new / raw, axis=0)
    ok = np.median(new, axis=0) <= np.asarray(limits)
    return Assessment(total, tuple(improvements.tolist()), tuple(ok.tolist()))


def fallback(order, first: Assessment) -> tuple[int, ...]:
    if first.accepted:
        raise ValueError("No follow-up after an accepted probe")
    if first.total.valid and first.phase_gain[order[0]] > GATE.gain:
        return tuple(order[:2])
    return (order[1],)


@dataclass
class Job:
    """An isolated, replaceable dispatch table. Restore its exact identity on failure."""

    live: tuple[Callable, ...]

    def restore(self, previous, actions):
        if (
            len(previous) != len(self.live)
            or len(set(actions)) != len(actions)
            or not (1 <= len(actions) <= GATE.budget)
        ):
            raise ValueError("Invalid bounded restoration")
        if not all(0 <= i < len(self.live) for i in actions):
            raise ValueError("Unknown worker")
        return tuple(previous[i] if i in actions else f for i, f in enumerate(self.live))

    def commit(self, expected, proposed, audit):
        if self.live is not expected:
            raise RuntimeError("Release changed during verification")
        if len(proposed) != len(self.live) or not all(callable(f) for f in proposed):
            raise ValueError("Invalid dispatch table")
        self.live = proposed
        keep = False
        try:
            keep = bool(audit())
            return keep
        finally:
            if not keep:
                self.live = expected
