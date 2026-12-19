"""Confirm one pilot-selected action at a high service level with unequal horizons."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from math import comb

from . import pilot, ranges

PILOT = 2
PRIMARY = 90
SCHEDULES = {90: (80, 29, 3), 95: (160, 59, 14)}


def probability(margin):
    if type(margin) is not int or not 0 < margin < 100:
        raise ValueError("Expected a percentage strictly between zero and one hundred")
    return Fraction(margin, 100)


@lru_cache(maxsize=256)
def cutoff(n, percent):
    if type(n) is not int or not 1 <= n <= 2000:
        raise ValueError("Invalid number of blocks")
    p = probability(percent)
    a, b = p.numerator, p.denominator
    total = 0
    denom = b**n
    for k in range(n, -1, -1):
        total += comb(n, k) * a**k * (b - a) ** (n - k)
        if 20 * total > denom:
            return k + 1
    raise AssertionError


def shortest(percent):
    p = probability(percent)
    n = 1
    while 20 * p**n > 1:
        n += 1
    return n


def minimum(s, percent):
    if type(s) is not int or not 1 <= s <= 64:
        raise ValueError("Invalid action size")
    r, m = shortest(percent), 2**s - 2
    f = shortest(100 - percent) if m else 0
    return r + m * f + max(r, f)


@dataclass(frozen=True)
class Layout:
    n: tuple[int, ...]
    k: tuple[int, ...]
    budget: int

    @property
    def possible(self):
        return all(x <= y for x, y in zip(self.k, self.n, strict=True))

    @property
    def complete(self):
        return max(self.n) + sum(self.n)


def layout(arms, q, balanced=False):
    if arms not in (1, 3) or q not in SCHEDULES:
        raise ValueError("Need a fixed one- or two-change comparison")
    budget, r, f = SCHEDULES[q]
    if balanced:
        r = f = min(59, (budget - 14) // (arms + 1))
    n = (r,) + (f,) * (arms - 1)
    k = (cutoff(r, q),) + (cutoff(f, 100 - q),) * (arms - 1)
    plan = Layout(n, k, budget)
    if 14 + plan.complete > budget or (not balanced and not plan.possible):
        raise ValueError("Invalid schedule")
    return plan


def nominate(rows, target, rank):
    """High-q pilot, no probability guarantee before confirmation."""
    choices = pilot.family(rank)
    tokens = frozenset(row.token for row in rows)
    if (
        len(rank) != 3
        or max(rank) >= len(target.limits)
        or len(rows) != PILOT
        or len(tokens) != PILOT
        or any(set(x.order) != {0, *choices} for x in rows)
    ):
        raise ValueError("Need two disjoint full pilot blocks on a three-change shortlist")
    pick = 0
    count = {}
    invalid = []
    for m in choices:
        observed = [row.witness(m, target, "separate") for row in rows]
        total = tuple(sum(v) for v in zip(*observed, strict=True))
        count[m] = total
        if any(not row.valid[m] for row in rows):
            invalid.append(m)
        elif not pick and total[0] == PILOT and all(x >= 1 for x in total[1:]):
            pick = m
    return pilot.Nominee(
        pick, tokens, target, "separate", 14, tuple(rank), 2, count, tuple(invalid)
    )


class Trial:
    def __init__(self, pick, q=PRIMARY, *, balanced=False):
        if (
            not pick.mask
            or pick.executions != 14
            or len(pick.tokens) != 2
            or pick.rule != "separate"
        ):
            raise ValueError("High-service-level trial needs one two-block nomination")
        self.pick = pick
        self.geom = ranges.Geometry.from_target(pick.target)
        self.ids = tuple(pilot.subsets(pick.mask))
        self.plan = layout(len(self.ids), q, balanced)
        self.grids = dict(zip(self.ids, zip(self.plan.n, self.plan.k, strict=True), strict=True))
        self.history = {m: [] for m in self.ids}
        self.seen = set()
        self.cost = pick.executions
        self.invalid = False

    def limits(self):
        if not self.plan.possible:
            return dict.fromkeys(self.ids, -1), -1
        lower = {}
        upper = ranges.LAST
        for m, v in self.history.items():
            n, k = self.grids[m]
            lower[m] = ranges.kth(v + [-1] * (n - len(v)), k)
            upper = min(upper, ranges.kth(v + [ranges.LAST] * (n - len(v)), k))
        return lower, upper

    @property
    def needed(self):
        if self.invalid or len(self.seen) >= self.plan.n[0]:
            return ()
        lo, hi = self.limits()
        if hi < 0:
            return ()
        return (
            0,
            self.pick.mask,
            *(m for m in self.ids[1:] if len(self.seen) < self.grids[m][0] and lo[m] < hi),
        )

    def add(self, row):
        required = self.needed
        if not required or row.token in self.seen or row.token in self.pick.tokens:
            raise ValueError("Repeated or unexpected confirmation observation")
        x = row.restrict(required)
        votes, _ = self.geom.votes(x, self.pick.mask, required[1:])
        self.invalid = not x.valid[self.pick.mask]
        for m, z in zip(required[1:], votes, strict=True):
            self.history[m].append(z)
        self.seen.add(x.token)
        self.cost += len(required)

    def result(self):
        if self.needed:
            raise ValueError("Incomplete trial")
        lower, upper = self.limits()
        if not self.invalid and min(lower.values()) != upper:
            raise ValueError("Unresolved vote")
        return ranges.Outcome(
            self.pick.mask,
            -1 if self.invalid else upper,
            self.cost,
            self.pick.executions + self.plan.complete,
            len(self.seen),
            self.invalid,
        )

    def dense(self, rows):
        if not self.plan.possible:
            return -1
        n = self.plan.n[0]
        if (
            len(rows) != n
            or len({r.token for r in rows}) != n
            or self.pick.tokens.intersection(r.token for r in rows)
        ):
            raise ValueError("Expected a disjoint fully measured schedule")
        if any(not x.valid[self.pick.mask] for x in rows):
            return -1
        values = [self.geom.votes(r, self.pick.mask)[0] for r in rows]
        return min(
            ranges.kth([r[j] for r in values[:s]], k)
            for j, (s, k) in enumerate(zip(self.plan.n, self.plan.k, strict=True))
        )


@dataclass(frozen=True)
class Decision:
    mask: int
    level: int
    cost: int
    full: int
    reason: str
    failures: tuple[int, ...] = ()

    @property
    def retained(self):
        return self.mask if self.reason == "retained" else 0


def resolve(pick, outcome, checked, failures=()):
    if not pick.mask:
        return Decision(0, -1, pick.executions, pick.executions, "no_nominee")
    if outcome.mask != pick.mask:
        raise ValueError("Wrong nominee")
    if outcome.veto:
        reason = "invalid"
    elif outcome.level < 0:
        reason = "insufficient"
    elif not checked:
        reason = "missing_checks"
    elif failures:
        reason = "behavior"
    else:
        reason = "retained"
    return Decision(
        pick.mask, outcome.level, outcome.cost, outcome.full_cost, reason, tuple(failures)
    )


def collect(rank, target, tokens, panel, read):
    """Schedule the predeclared 90% live protocol. Only ask for predetermined observations."""
    if (
        len(tokens) != 31
        or len(panel) != 4
        or len(set(tokens + panel)) != len(tokens) + len(panel)
        or any(type(t) is not int for t in (*tokens, *panel))
    ):
        raise ValueError("Expected a pilot, 29 confirmation and four disjoint boundary inputs")

    def block(t, arms, edge=False):
        row = read(t, arms, edge)
        if row.token != t or set(row.order) != set(arms):
            raise ValueError("Wrong block")
        return row

    arms = (0, *pilot.family(rank))
    pick = nominate([block(t, arms) for t in tokens[:2]], target, rank)
    if not pick.mask:
        return resolve(pick, None, False)
    trial = Trial(pick)
    for t in tokens[2:]:
        if not trial.needed:
            break
        trial.add(block(t, trial.needed))
    outcome = trial.result()
    if outcome.level < 0:
        return resolve(pick, outcome, False)
    failed = [t for t in panel if not block(t, (0, pick.mask), True).valid[pick.mask]]
    return resolve(pick, outcome, True, failed)
