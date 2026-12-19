"""Pre-specified tests of both joint benefit and per-edit effect under deletion.

Bit j restores the j-th ranked worker. Only the proposed set and its immediate
subsets may enter a decision. No optimization over measured factorial arms.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from .jobs import GATE, Alarm, Assessment, Comparison, assess
from .verification import Evidence, Pair, check

POLICIES = ("total", "phase", "necessary", "adaptive")


@dataclass(frozen=True)
class Block:
    seed: int
    order: tuple[int, ...]
    elapsed: tuple[tuple[int, ...], ...]
    outputs: tuple[bool, ...]

    def __post_init__(self):
        m = len(self.elapsed)
        if m not in (2, 4) or sorted(self.order) != list(range(m)) or len(self.outputs) != m:
            raise ValueError("Expected a complete block in a random permutation")
        if (
            not all(isinstance(flag, bool) for flag in self.outputs)
            or not self.outputs[0]
            or any(
                len(t) < 2
                or len(t) != len(self.elapsed[0])
                or not all(math.isfinite(x) and x > 0 for x in t)
                for t in self.elapsed
            )
        ):
            raise ValueError("Misaligned arms or invalid times")


@dataclass(frozen=True)
class Certificate:
    whole: Assessment
    members: tuple[Evidence, ...]

    def passes(self, policy):
        if policy not in POLICIES:
            raise ValueError("Unknown certificate")
        if policy == "total":
            return self.whole.total.accepted
        if policy == "phase":
            return self.whole.accepted
        return self.whole.accepted and all(e.accepted for e in self.members)


def edits(order, mask):
    if mask not in (1, 2, 3):
        raise ValueError("Unknown subset of two workers")
    return tuple(order[i] for i in (0, 1) if mask & (1 << i))


def certify(blocks: Sequence[Block], alarm: Alarm, mask: int) -> Certificate:
    order = alarm.order["projection"]
    members = edits(order, mask)
    if (
        len({b.seed for b in blocks}) != GATE.samples
        or len(blocks) != GATE.samples
        or any(len(b.elapsed) <= mask for b in blocks)
    ):
        raise ValueError("Missing or repeated randomized blocks")
    job = [
        Comparison(
            b.elapsed[0], b.elapsed[mask], b.outputs[mask], b.order.index(mask) < b.order.index(0)
        )
        for b in blocks
    ]
    perf = assess(job, alarm.limits)
    contrasts = []
    for slot in members:
        subset = mask ^ (1 << order.index(slot))
        local = [
            Pair(
                b.elapsed[subset][slot],
                b.elapsed[mask][slot],
                b.outputs[subset] and b.outputs[mask],
                b.order.index(mask) < b.order.index(subset),
            )
            for b in blocks
        ]
        contrasts.append(check(local, alarm.limits[slot], GATE))
    return Certificate(perf, tuple(contrasts))


def request_second(policy, alarm, first, blocks):
    """Return a fixed mask using the first, two-arm sample only."""
    if first.passes(policy):
        return None
    a, b = alarm.order["projection"][:2]
    if not first.whole.total.valid or first.whole.phase_gain[a] <= GATE.gain:
        return 2
    if (
        policy == "adaptive"
        and statistics.median(q.elapsed[0][b] for q in blocks) <= alarm.limits[b]
    ):
        return 1
    return 3
