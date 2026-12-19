"""Plan bounded local interventions on a three-worker release with competing effects.

The eight-arm observations are a benchmarking device. Only the target and
required contrasts of a fixed proposal can affect its acceptance. Masks index
physical worker slots; the two-worker certificate uses projection rank.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

from .jobs import GATE, Alarm, Comparison, assess
from .subsets import Block, certify
from .verification import Pair, check

POLICIES = (
    "release",
    "checked-release",
    "top",
    "total",
    "phase",
    "necessary",
    "adaptive",
    "scheduled-phase",
    "threshold",
)
MEMBER = ("necessary", "adaptive")
ONLY_TOTAL = ("total", "top", "checked-release")


@dataclass(frozen=True)
class Trial:
    seed: int
    order: tuple[int, ...]
    elapsed: tuple[tuple[int, ...], ...]
    outputs: tuple[bool, ...]

    def __post_init__(self):
        if (
            len(self.elapsed) != 8
            or sorted(self.order) != list(range(8))
            or len(self.outputs) != 8
            or not self.outputs[0]
            or any(type(o) is not bool for o in self.outputs)
            or any(
                len(row) != 3 or any(type(u) is not int or u <= 0 for u in row)
                for row in self.elapsed
            )
        ):
            raise ValueError("Invalid mixed-release block")


class Selection(NamedTuple):
    first: int
    second: int
    chosen: int


def bits(mask):
    return tuple(i for i in range(3) if mask & (1 << i))


def shortlist(alarm: Alarm):
    i, j = alarm.order["projection"][:2]
    return 1 << i, 1 << j


def pair_check(blocks, alarm, target):
    if (
        not 1 <= target <= 7
        or len(blocks) != GATE.samples
        or len({r.seed for r in blocks}) != GATE.samples
    ):
        raise ValueError("Need a prespecified change and ten matched blocks")
    return assess(
        [
            Comparison(
                r.elapsed[0],
                r.elapsed[target],
                r.outputs[target],
                r.order.index(target) < r.order.index(0),
            )
            for r in blocks
        ],
        alarm.limits,
    )


def deletion_check(blocks, alarm, target):
    a, b = shortlist(alarm)
    mapping = (0, a, b, a | b)
    if target not in mapping[1:]:
        raise ValueError("Proposal outside the shortlist")
    # Singleton contrasts need only the control and singleton configurations.
    if target in (a, b):
        result = pair_check(blocks, alarm, target)
        if not result.accepted:
            return False

        slot = bits(target)[0]
        return check(
            [
                Pair(
                    r.elapsed[0][slot],
                    r.elapsed[target][slot],
                    r.outputs[target],
                    r.order.index(target) < r.order.index(0),
                )
                for r in blocks
            ],
            alarm.limits[slot],
            GATE,
        ).accepted
    local = [
        Block(
            x.seed,
            tuple(mapping.index(k) for k in x.order if k in mapping),
            tuple(x.elapsed[k] for k in mapping),
            tuple(x.outputs[k] for k in mapping),
        )
        for x in blocks
    ]
    return certify(local, alarm, 3).passes("adaptive")


def passes(policy, blocks, alarm, target):
    if policy not in POLICIES:
        raise ValueError("Unknown verification policy")
    if policy == "release":
        return True
    if policy in MEMBER:
        return deletion_check(blocks, alarm, target)
    ev = pair_check(blocks, alarm, target)
    return ev.total.accepted if policy in ONLY_TOTAL else ev.accepted


def plan(policy, alarm, records):
    a, b = shortlist(alarm)
    if policy in ("release", "checked-release"):
        return 7
    if policy == "threshold":
        pair = records[alarm.index - 1 : alarm.index + 1]
        return (
            sum(
                1 << i
                for i in bits(a | b)
                if all(
                    r.durations[i] / r.calls[i] > alarm.limits[i] / records[alarm.index].calls[i]
                    for r in pair
                )
            )
            or a
        )
    if policy not in POLICIES:
        raise ValueError("Unknown strategy")
    return a


def retry(policy, alarm, first, blocks):
    if policy in ("release", "checked-release", "top"):
        return 0
    a, b = shortlist(alarm)
    if policy == "threshold":
        return a if first == a | b else a | b
    i, j = alarm.order["projection"][:2]
    ev = pair_check(blocks, alarm, first)
    if not ev.total.valid or ev.phase_gain[i] <= GATE.gain:
        return b
    if (
        policy in ("adaptive", "scheduled-phase")
        and statistics.median(r.elapsed[0][j] for r in blocks) <= alarm.limits[j]
    ):
        return a
    return a | b


def select(policy, alarm, records, initial, follow):
    """Freeze the first proposal before screen 1, the second before screen 2."""
    x = plan(policy, alarm, records)
    if passes(policy, initial, alarm, x):
        return Selection(x, 0, x)
    y = retry(policy, alarm, x, initial)
    return Selection(x, y, y if y and passes(policy, follow, alarm, y) else 0)


def executions(policy, selection):
    """Counts the required arms, excluding the extra benchmark observations."""
    if policy == "release":
        return 0
    return GATE.samples * sum(
        4 if policy in MEMBER and len(bits(x)) == 2 else 2 for x in selection if x
    )


def untouched(rows, limits):
    """Twenty disjoint requests, never used to make or confirm a decision."""
    if len(rows) != 20 or len({x.seed for x in rows}) != 20:
        raise ValueError("Expected twenty independent assessment blocks")
    times = np.asarray([b.elapsed for b in rows], float)
    totals = times.sum(axis=2)
    valid = np.asarray([b.outputs for b in rows], bool).all(axis=0)
    gains = np.median(1 - totals / totals[:, [0]], axis=0)
    healthy = np.median(totals, axis=0) <= sum(limits)
    ok = (gains > GATE.gain) & healthy & valid
    result = {}
    for m in range(8):
        local = [np.median(times[:, m, i] / times[:, m ^ (1 << i), i] - 1) for i in bits(m)]
        alternatives = [
            s
            for s in range(1, m)
            if s & m == s and valid[m] and ok[s] and np.median(totals[:, s] / totals[:, m]) <= 0.95
        ]
        result[m] = {
            "common": bool(ok[m]),
            "gain": float(gains[m]),
            "valid": bool(valid[m]),
            "unresolved": bool((np.median(times[:, m], axis=0) > limits).any()),
            "harm": any(v > 0.2 for v in local),
            "dominated": bool(alternatives),
            "harm_slots": [i for i, x in zip(bits(m), local, strict=True) if x > 0.2],
            "faster_subsets": alternatives,
        }
    return result
