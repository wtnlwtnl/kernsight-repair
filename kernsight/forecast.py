"""Choose a rollback from the alarm alone. A forecast never counts as a timing vote."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from . import pilot
from .minimal import Target

POLICIES = ("first", "threshold", "substitute", "hybrid")


@dataclass(frozen=True)
class Snapshot:
    """Two alarm readings, in physical slot order, and their warm predictions."""

    cost: tuple[tuple[float, ...], ...]
    warm: tuple[tuple[float, ...], ...]

    def __post_init__(self):
        if (
            len(self.cost) != 2
            or len(self.warm) != 2
            or len(self.cost[0]) < 2
            or any(
                len(row) != len(self.cost[0]) or any(not isfinite(x) or x <= 0 for x in row)
                for row in (*self.cost, *self.warm)
            )
        ):
            raise ValueError("Need two paired, positive cost vectors")

    def direct(self, policy: str, rank: tuple[int, ...], local: bool) -> int:
        """Return a physical mask, or zero. No fallback is implied by a zero."""
        if tuple(sorted(rank)) != tuple(range(len(self.cost[0]))) or policy not in POLICIES:
            raise ValueError("Invalid priority or policy")
        readings = tuple(zip(self.cost, self.warm, strict=True))
        if policy == "first":
            return 1 << rank[0]
        if policy == "threshold":
            return sum(
                1 << i for i in rank[:2] if all(row[i] > 1.5 * warm[i] for row, warm in readings)
            ) or (1 << rank[0])
        for mask in pilot.family(rank):
            for row, warm in readings:
                goal = Target(tuple(1.5 * b for b in warm), rank[:2], local=local)
                guess = tuple(warm[j] if mask & (1 << j) else x for j, x in enumerate(row))
                if not goal.timely(row, guess):
                    break
            else:
                return mask
        return 0


def direct_choice(mask: int, goal: Target, rank: tuple[int, ...]):
    """A direct decision starts with no timing votes and zero pilot executions."""
    if mask not in (0, *pilot.family(rank)) or tuple(sorted(rank)) != tuple(
        range(len(goal.limits))
    ):
        raise ValueError("Invalid forecast")
    return pilot.Nominee(mask, frozenset(), goal, "separate", 0, rank, 2, {}, ())
