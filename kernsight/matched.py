"""Matched whole-program timings with explicit unknown measurements and output failures.

Both experiments have two candidate edits to a single program. They can
either replace the same code (two alternatives) or compose (three actions).
"""

from __future__ import annotations

import math
import statistics
from dataclasses import asdict, dataclass

from . import pilot as p


@dataclass(frozen=True)
class Program:
    limit_ns: float

    def __post_init__(self):
        if not 0 < self.limit_ns < math.inf:
            raise ValueError("Invalid predeclared limit")

    @property
    def limits(self):
        # Each reversible edit concerns the same whole-program target.
        return (self.limit_ns,) * 2

    def timely(self, control, arm):
        return 5 * arm < 4 * control and arm <= self.limit_ns


@dataclass(frozen=True)
class Sample:
    token: int
    order: tuple[int, ...]
    elapsed: dict[int, int | None]
    valid: dict[int, bool]

    def __post_init__(self):
        if (
            type(self.token) is not int
            or len(self.order) != len(set(self.order))
            or set(self.elapsed) != set(self.order)
            or set(self.valid) != set(self.order)
            or 0 not in self.order
        ):
            raise ValueError("Incomplete observation")
        for m, t in self.elapsed.items():
            if (
                type(m) is not int
                or m < 0
                or type(self.valid[m]) is not bool
                or (t is not None and (type(t) is not int or t < 1))
                or (t is None and self.valid[m])
            ):
                raise ValueError("Invalid measurement")
        if not self.valid[0] and any(self.valid.values()):
            raise ValueError("A missing control invalidates all contrasts")

    def restrict(self, required):
        keys = set(required)
        if not keys <= set(self.order):
            raise ValueError("Contrast not observed")
        return Sample(
            self.token,
            tuple(m for m in self.order if m in keys),
            {m: self.elapsed[m] for m in keys},
            {m: self.valid[m] for m in keys},
        )

    def hit(self, m, target):
        return self.valid[m] and target.timely(self.elapsed[0], self.elapsed[m])

    def witness(self, action, target, rule):
        _, first, *rest = p.contrasts(action, rule)
        terms = (
            self.hit(first, target),
            *(self.valid[k] and not self.hit(k, target) for k in rest),
        )
        return terms if rule == "separate" else (all(terms),)


def score(rows, target, family):
    """Unobserved or invalid proper subsets cannot establish necessity."""
    if not rows or len({r.token for r in rows}) != len(rows):
        raise ValueError("Use distinct observations")
    result = {}

    def cell(m):
        present = [(row.elapsed[0], row.elapsed[m]) for row in rows if row.valid[m]]
        valid = len(present) == len(rows)
        hits = sum(row.hit(m, target) for row in rows)
        paired = present and [t / prior for prior, t in present]
        stats = {
            "n": len(rows),
            "valid": len(present),
            "hits": hits,
            "majority": valid and 2 * hits > len(rows),
            "median_ns": statistics.median(t for _, t in present) if present else None,
            "median_ratio": statistics.median(paired) if present else None,
        }
        return stats

    for m in rows[0].order:
        result[m] = cell(m)
    for action in family:
        row = result[action]
        others = [result[u] for u in p.subsets(action) if u != action]
        row["witnesses"] = sum(r.witness(action, target, "joint")[0] for r in rows)
        row["minimal"] = row["majority"] and all(
            u["valid"] == len(rows) and not u["majority"] for u in others
        )
    return result


def choose(rows, target, *, compose):
    """With 3+13 blocks, nominate once and confirm on fresh observations."""
    if len(rows) != 16 or len({r.token for r in rows}) != 16:
        raise ValueError("Expected 16 disjoint decision requests")
    order = (0, 1)
    width = 2 if compose else 1
    family = p.family(order, width)
    pick = p.nominate(rows[:3], target, order, width=width)
    result = p.finish(pick, rows[3:])
    stats = score(rows[3:], target, family)
    # Compare the pruned decision with a direct full-horizon count, not a second choice.
    selected = result.nominee
    confirmed = bool(
        selected and stats[selected]["valid"] == 13 and stats[selected]["witnesses"] >= 10
    )
    if result.confirmed != (selected if confirmed else 0):
        raise ValueError("Futility pruning changed the outcome")
    return asdict(result)
