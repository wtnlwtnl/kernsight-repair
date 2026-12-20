"""One-shot monitoring of serial queries with named, reversible access paths.

Inputs at position i are the elapsed duration and the bit set of optional
indexes used by the ith query. Index i has a designated own query i for
breaking ties. Cross-query use can be arbitrary. No switch time is needed.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .jobs import GATE, WARM, Observation
from .minimal import Target
from .monitor import Stream

RULES = ("aligned", "lost", "any", "time")


@dataclass(frozen=True)
class Proposal:
    index: int
    limits: tuple[float, ...]
    orders: dict[str, tuple[int, ...]]
    losses: tuple[int, ...]
    score: tuple[float, ...]

    @property
    def target(self):
        return Target(self.limits, self.orders["plan"][:2], local=False)


class Paths:
    """Each chart position uses only the prefix up to that position."""

    def __init__(self, rows: Sequence[Observation], plans: Sequence[Sequence[int]]):
        self.stream = Stream.from_records(rows)
        n, size = self.stream.times.shape
        self.size = size
        if (
            len(plans) != n
            or size > 62
            or any(len(p) != size for p in plans)
            or any(type(m) is not int or not 0 <= m < 1 << size for p in plans for m in p)
            or any(row.calls != (1,) * size for row in rows)
        ):
            raise ValueError("Need one valid access mask and one call per query")
        data = np.asarray(plans, dtype=np.int64)
        baseline = np.bitwise_and.reduce(data[:WARM], axis=0)
        potential = np.bitwise_or.reduce(data[:WARM], axis=0)
        # Index 0 on every chart is the first post-reference position.
        missing = np.zeros_like(data[WARM:])
        gained = np.zeros_like(missing)
        missing[1:] = baseline & ~(data[WARM:-1] | data[WARM + 1 :])
        gained[1:] = ~potential & data[WARM:-1] & data[WARM + 1 :]
        self.missing = missing
        over = self.stream.charts["contract"] > 1
        lost = missing != 0
        self.signals = {
            "aligned": (lost & (over[:, :1] | over[:, 1:])).any(axis=1),
            "lost": lost.any(axis=1),
            "any": (lost | (gained != 0)).any(axis=1),
            "time": over.any(axis=1),
        }

    @property
    def limits(self):
        return tuple((1.5 * self.stream.expected[0]).tolist())

    def first(self, rule="aligned", *, start=WARM):
        if rule not in RULES or type(start) is not int or start < WARM:
            raise ValueError("Unknown alarm rule or invalid start")
        indices = np.flatnonzero(self.signals[rule][start - WARM :])
        return start + int(indices[0]) if len(indices) else None

    def propose(self, at: int, candidates: Sequence[int]):
        ids = tuple(sorted(candidates))
        if (
            type(at) is not int
            or not WARM <= at < len(self.stream.times)
            or len(set(ids)) != len(ids)
            or len(ids) < 2
            or any(type(i) is not int or not 0 <= i < self.size for i in ids)
        ):
            raise ValueError("Expected an observed position and distinct eligible slots")
        segment = slice(at - 1, at + 1)
        times = self.stream.times[segment]
        base = self.stream.expected[segment]
        total = times.sum(axis=1)
        gap = np.maximum(GATE.gain * total, total - sum(self.limits))
        signed = ((times - base) / gap[:, None]).min(axis=0)
        lost = tuple(self.missing[at - WARM].tolist())
        scores = [0.0] * self.size
        counts = [0] * self.size
        for j, mask in enumerate(lost):
            for i in ids:
                if mask & (1 << i):
                    scores[i] += max(0.0, float(signed[j]))
                    counts[i] += 1
        orders = {
            "plan": tuple(sorted(ids, key=lambda i: (-scores[i], -signed[i]))),
            "time": tuple(sorted(ids, key=lambda i: -signed[i])),
            "static": tuple(sorted(ids, key=lambda i: -counts[i])),
            "order": ids,
        }
        return Proposal(at, self.limits, orders, lost, tuple(scores))
