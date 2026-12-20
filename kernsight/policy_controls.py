"""Explicit alternatives to the compressed pilot rule for small stage counts.

An assignment lists one action per protected mask. Only the pilot selects
it. All requested assignments must survive the same simultaneous test.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

from . import deadlines, grades, pilot


class Evidence(NamedTuple):
    valid: int
    hits: tuple[int, ...]


class Counts:
    """Exhaustive votes for every selection of up to eight stage deadlines."""

    def __init__(self, rows, target, arms):
        self.n = len(rows)
        if not rows or len({row.token for row in rows}) != self.n:
            raise ValueError("Missing or repeated requests")
        self.width = len(target.limits)
        if self.width > 8 or len(arms) != len(set(arms)) or not arms or 0 in arms:
            raise ValueError("Need up to eight stages and distinct non-control actions")
        self.masks = range(1 << self.width)
        self.table = {}
        for a in arms:
            count = 0
            hits = [0] * len(self.masks)
            for row in rows:
                if a not in row.valid:
                    raise ValueError("Missing measured alternative")
                if not row.valid[a]:
                    continue
                count += 1
                if target.timely(row.elapsed[0], row.elapsed[a], total_only=True):
                    valid_mask = sum(
                        1 << i
                        for i, (x, cap) in enumerate(
                            zip(row.elapsed[a], target.limits, strict=True)
                        )
                        if x <= cap
                    )
                    hits[0] += 1
                    for satisfied in pilot.subsets(valid_mask) if valid_mask else ():
                        hits[satisfied] += 1
            self.table[a] = Evidence(count, tuple(hits))

    def passes(self, action, j, k):
        outcome = self.table[action]
        return (
            outcome.valid == self.n
            and outcome.hits[j] >= k
            and all(
                self.table[b].valid - self.table[b].hits[j] >= k
                for b in pilot.subsets(action)
                if b != action
            )
        )

    def confirms(self, choices, k, guards):
        if (
            len(choices) != len(self.masks)
            or type(k) is not int
            or not 1 <= k <= self.n
            or any(type(guards.get(a)) is not bool for a in set(choices))
        ):
            raise ValueError("Incomplete trial conditions")
        return all(guards[a] and self.passes(a, j, k) for j, a in enumerate(choices))


@dataclass(frozen=True)
class Schedule:
    mapping: tuple[int, ...]
    arms: tuple[int, ...]
    n: int
    k: int
    screen: int

    @property
    def cost(self):
        return self.screen + self.n * (len(self.arms) + 1)


def schedule(mapping, *, matched=False, candidates=3):
    if candidates not in (2, 3):
        raise ValueError("Expected a two- or three-candidate pilot")
    screen, maximum = (21, 26) if candidates == 3 else (12, 17)
    if not mapping:
        return Schedule((), (), 0, 0, screen)
    if any(type(a) is not int or a <= 0 or a.bit_count() > 2 for a in mapping):
        raise ValueError("A complete assignment requires an action at every mask")
    arms = tuple(sorted({b for a in set(mapping) for b in pilot.subsets(a)}))
    if (
        len(arms) > (6 if candidates == 3 else 3)
        or sum(1 for a in arms if a.bit_count() == 1) > candidates
    ):
        raise ValueError("Too many actions for this pilot")
    design = grades.Design(8, 7) if matched else grades.design(screen, len(arms) + 1, maximum)
    plan = Schedule(mapping, arms, design.n, design.k, screen)
    if plan.cost > 80:
        raise ValueError("Budget exceeded")
    return plan


def proposals(screen, target, rank, *, allow_open=True):
    """Freeze one explicit pilot map per comparator, with shared tie breaking."""
    if len(screen) != 3 or len(rank) not in (2, 3):
        raise ValueError("Expected a three-input pilot")
    fixed = deadlines.plan(screen, target, rank)
    family = pilot.family(rank)
    votes = Counts(screen, target, family)

    def first(options, j):
        return next((a for a in options if votes.passes(a, j, 2)), 0)

    last = votes.masks.stop - 1
    anchor = first(family, last)
    if anchor != (fixed.rule.default if fixed else 0):
        raise ValueError("Pilot anchor discrepancy")
    if not anchor:
        return {}
    inside = [a for a in family if a & anchor == a]
    simple = first([a for a in inside if a != anchor], 0)
    constant = (anchor,) * len(votes.masks)
    switch = constant
    if simple:
        j = max(range(votes.width), key=lambda bit: votes.table[simple].hits[last ^ (1 << bit)])
        switch = tuple(anchor if mask & (1 << j) else simple for mask in votes.masks)

    def enumeration(options):
        values = tuple(first(options, j) for j in votes.masks)
        return values if all(values) else ()

    policies = {
        "fixed": constant,
        "switch": switch,
        "restricted": enumeration(inside),
        "boundary": tuple(fixed.rule.lookup(mask) for mask in votes.masks),
    }
    if allow_open:
        policies["open"] = enumeration(family)
    if any(x and x[-1] != anchor for x in policies.values()):
        raise ValueError("Failed to hold initial proposal fixed")
    return policies
