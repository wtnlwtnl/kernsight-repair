"""Separate a software change from a change in calls per measurement.

C and N are physical bits in a diagnostic experiment. N can never stand in
for a program patch. All displayed ratios use per-invocation timings.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import asdict, dataclass

from . import pilot as p
from .attribution import crossings
from .jobs import WARM

C, N = 1, 2
LABEL = {0: "none", C: "code", N: "count", C | N: "both"}
HORIZON = 36


@dataclass(frozen=True)
class Batches:
    """Normalize the four cells to a common count with integer arithmetic."""

    before: int
    after: int

    def __post_init__(self):
        if not all(type(x) is int and x > 0 for x in (self.before, self.after)):
            raise ValueError("Use positive integer call counts")

    @property
    def arms(self):
        return (0, C) if self.before == self.after else (0, C, N, C | N)

    @property
    def scale(self):
        return math.lcm(self.before, self.after)

    def calls(self, mask):
        if mask not in self.arms:
            raise ValueError("Unknown or redundant cell")
        return self.before if mask & N else self.after

    def scaled(self, mask, ns):
        if type(ns) is not int or ns <= 0:
            raise ValueError("A missing or failed invocation provides no evidence")
        return ns * (self.scale // self.calls(mask))

    def observation(self, index, row):
        if sorted(m for m, _ in row) != list(self.arms):
            raise ValueError("Missing, duplicate or invalid version/count cell")
        return p.Block(
            index,
            tuple(m for m, _ in row),
            {m: (self.scaled(m, ns),) for m, ns in row},
            {m: True for m in self.arms},
        )


@dataclass(frozen=True)
class PerCall:
    """Limits use twice the warm median to avoid rounding the inequality."""

    twice_reference: int

    @property
    def limits(self):
        # Two switches affect one observable. There is no per-switch limit.
        return (0.75 * self.twice_reference,) * 2

    def timely(self, control, arm):
        return 5 * arm[0] < 4 * control[0] and 4 * arm[0] <= 3 * self.twice_reference


def compare(rows, target, current, change, scale):
    point = [r.elapsed[current][0] for r in rows]
    other = [r.elapsed[change][0] for r in rows]
    hits = sum(target.timely((x,), (y,)) for x, y in zip(point, other, strict=True))
    return {
        "hits": hits,
        "majority": hits > len(rows) // 2,
        "median_ns": statistics.median(other) / scale,
        "median_ratio": statistics.median(y / x for x, y in zip(point, other, strict=True)),
    }


def assess(samples, target, batches):
    if len(samples) != 20:
        raise ValueError("Assess on a disjoint 20 observations")
    results = {}
    for action in batches.arms[1:]:
        row = compare(samples, target, 0, action, batches.scale)
        smaller = [results[s] for s in p.subsets(action) if s != action]
        row.update(
            joint=sum(r.witness(action, target, "joint")[0] for r in samples),
            minimal=row["majority"] and not any(v["majority"] for v in smaller),
            strong_minimal=row["hits"] >= 17 and all(v["hits"] <= 3 for v in smaller),
        )
        results[action] = row
    return {
        "current_ns": statistics.median(r.elapsed[0][0] for r in samples) / batches.scale,
        "cells": {LABEL[m]: row for m, row in results.items()},
        "code_at_old_number": compare(
            samples, target, N if N in batches.arms else 0, batches.arms[-1], batches.scale
        ),
    }


def tested(action, screen, fresh, target):
    """Check one fixed, potentially compound change against the installed version."""
    if len(screen) != 3 or len(fresh) != 13 or len({x.token for x in screen + fresh}) != 16:
        raise ValueError("Three pilot and thirteen fresh blocks are required")
    hits = sum(b.witness(action, target, "pass")[0] for b in screen)
    if hits < 2:
        return p.Decision(0, 0, 6, 6)
    # Only feasibility of this fixed action is at issue, even when it has two parts.
    pick = p.Nominee(
        action,
        frozenset(b.token for b in screen),
        target,
        "pass",
        6,
        (),
        action.bit_count(),
        {action: (hits,)},
        (),
    )
    return p.finish(pick, fresh)


def plan(screen, audit, target, batches, enabled):
    methods = ("joint", "code", "bundle")
    if not enabled:
        return dict.fromkeys(methods, p.Decision(0, 0, 0, 0))
    order = (1, 0) if N in batches.arms else (0,)
    chosen = p.nominate(screen, target, order, width=len(order))
    return {
        "joint": p.finish(chosen, audit),
        "code": tested(C, screen, audit, target),
        "bundle": tested(batches.arms[-1], screen, audit, target),
    }


def analyze(batches, switch, prefix, saved, *, compatible):
    """Return a complete record for one public interval, test and environment.

    No exposure to the assessment sample or functional guard during selection.
    On missing observations, the caller reports an incomplete measurement.
    """
    if (
        len(prefix) != switch + 12
        or not 20 <= switch <= 28
        or len(saved) != HORIZON
        or type(compatible) is not bool
    ):
        raise ValueError("Incomplete monitor or trial")
    full = batches.arms[-1]
    curve = [batches.scaled(full if i < switch else 0, x) for i, x in enumerate(prefix)]
    alarm = crossings(curve)
    # Re-run the clock on the observed prefix to guard against accidental look-ahead.
    if alarm is not None and crossings(curve[: alarm + 1]) != alarm:
        raise ValueError("Clock depends on the future")
    enabled = alarm is not None and alarm >= switch
    warm = sorted(curve[:WARM])
    baseline = sum(warm[WARM // 2 - 1 : WARM // 2 + 1])
    target = PerCall(baseline)
    observations = [batches.observation(i, row) for i, row in enumerate(saved)]
    decisions = plan(observations[:3], observations[3:16], target, batches, enabled)
    reference = assess(observations[16:], target, batches)
    details = {}
    for name, result in decisions.items():
        action = result.confirmed
        veto = bool(action & C and not compatible)
        decision = 0 if veto else action
        row = reference["cells"].get(LABEL[action])
        details[name] = {
            **asdict(result),
            "veto": veto,
            "retained": decision,
            "minimal": bool(row and row["minimal"]),
            "strong_minimal": bool(row and row["strong_minimal"]),
            "late": bool(row and not row["majority"]),
            "excess": bool(row and row["majority"] and not row["minimal"]),
        }
    return {
        "alarm": alarm,
        "early": alarm is not None and not enabled,
        "eligible": enabled,
        "reference_ns": baseline / (2 * batches.scale),
        "observed_ratio": 2 * statistics.median(curve[switch:]) / baseline,
        "assessment": reference,
        "methods": details,
    }
