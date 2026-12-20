"""Confirm one to three independent code edits on any positive number of timed stages.

A row contains matched measurements by edit mask. The zero mask denotes the installation.
Use None for a failed invocation or an invalid result. No time is guessed for that cell.
A failed installation cannot serve as a control. This API uses the nominal deadlines.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations

from . import grades, pilot
from . import necessity as ns

Times = tuple[int, ...]


@dataclass(frozen=True)
class Row:
    request: int
    variants: Mapping[int, Times | None]

    def __post_init__(self):
        if type(self.request) is not int or not self.variants.get(0):
            raise ValueError("Need an integer request and valid installation")
        width = len(self.variants[0])
        for mask, values in self.variants.items():
            if type(mask) is not int or mask < 0:
                raise ValueError("Invalid edit mask")
            if values is not None and (
                type(values) is not tuple
                or len(values) != width
                or any(type(x) is not int or x <= 0 for x in values)
            ):
                raise ValueError("Need positive whole time units for each stage")


def validate(rows, limits, arms):
    """A missing planned run differs from a run with a known invalid output."""
    if (
        type(limits) is not tuple
        or not limits
        or any(type(x) not in (int, float) or not math.isfinite(x) or x <= 0 for x in limits)
    ):
        raise ValueError("Need positive finite stage limits")
    tokens = frozenset(r.request for r in rows)
    if not rows or len(tokens) != len(rows):
        raise ValueError("No matched requests or repeated IDs")
    for r in rows:
        if len(r.variants[0]) != len(limits) or not set(arms) <= r.variants.keys():
            raise ValueError("Missing stage or edit measurement")
    return tokens


def votes(rows: Sequence[Row], limits: tuple[float, ...], arm: int) -> ns.Votes:
    """Apply strict 20% savings and inclusive job and stage ceilings."""
    if type(arm) is not int or arm <= 0:
        raise ValueError("Need an edit")
    validate(rows, limits, [arm])
    yes = []
    possible = []
    valid = True
    for r in rows:
        t = r.variants[arm]
        if t is None:
            valid = False
            yes.append(-1)
            possible.append((1 << len(limits)) - 1)
            continue
        mask = -1
        if 5 * sum(t) < 4 * sum(r.variants[0]) and sum(t) <= sum(limits):
            mask = sum(1 << j for j, x in enumerate(t) if x <= limits[j])
        yes.append(mask)
        possible.append(mask)
    return ns.Votes(len(limits), tuple(yes), tuple(possible), valid)


def obligations(table, arm, mask):
    return (
        len(table[arm].hit_rows(mask)),
        *(len(table[b].miss_rows(mask)) for b in ns.proper(arm)),
    )


def select(table, order):
    """Compress the pilot response without equating edit bits with deadline bits."""
    width = table[order[0]].width
    full = (1 << width) - 1
    default = next(
        (a for a in order if table[a].valid and min(obligations(table, a, full)) >= 2), 0
    )
    if not default:
        return None
    labels = []
    for size in range(1, default.bit_count()):
        region = {}
        for a in order:
            if a.bit_count() != size or not ns.within(a, default) or not table[a].valid:
                continue
            for x, y in combinations(table[a].hard, 2):
                if min(x, y) >= 0:
                    region.setdefault(x & y, a)
        for cover, arm in region.items():
            if any(ns.within(cover, k) for k, _ in labels):
                continue
            if any(cover != k and ns.within(cover, k) for k in region):
                continue
            labels.append((cover, arm))
    return ns.Policy(width, default, tuple(labels))


@dataclass(frozen=True)
class Design:
    policy: ns.Policy
    limits: tuple[float, ...]
    tokens: frozenset[int]
    pilot_cost: int
    horizon: grades.Design

    @property
    def edits(self):
        return tuple(sorted(pilot.subsets(self.policy.default)))

    @property
    def cost(self):
        return self.pilot_cost + (1 + len(self.edits)) * self.horizon.n

    def confirm(self, rows: Sequence[Row], guards: Mapping[int, bool]):
        if len(rows) != self.horizon.n or self.tokens.intersection(
            validate(rows, self.limits, self.edits)
        ):
            raise ValueError("Use only the preset number of fresh requests")
        table = {a: votes(rows, self.limits, a) for a in self.edits}
        k = self.horizon.k
        anchor = ns.violation(self.policy, table, k, k, guards, anchor_only=True)
        rule = ns.violation(self.policy, table, k, k, guards)
        return ns.Verdict(self.policy, anchor, rule, self.cost)


def plan(screen: Sequence[Row], limits: tuple[float, ...], rank: Sequence[int]) -> Design | None:
    """Rank is a permutation of edit indices starting at zero, independent of stage count."""
    if len(screen) != 3 or not 1 <= len(rank) <= 3 or sorted(rank) != list(range(len(rank))):
        raise ValueError("Three pilot requests, one to three edits and a complete order required")
    order = pilot.family(rank, len(rank))
    tokens = validate(screen, limits, order)
    policy = select({a: votes(screen, limits, a) for a in order}, order)
    if policy is None:
        return None
    cost = 3 * (1 << len(rank))
    if len(rank) == 2:
        design = grades.Design(16, 12)
    else:
        design = grades.design(cost, 1 << policy.default.bit_count(), 26)
    return Design(policy, limits, tokens, cost, design)
