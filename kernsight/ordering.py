"""Freeze a sequence of partial answers for jobs with two to eight deadlines.

The pilot ranks choices, not fresh data. One all-stage decision, or a
job-only fallback chosen strictly in the pilot, always comes first.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from . import deadlines as dd
from . import grades, minimal, pilot, ranges


@dataclass(frozen=True, order=True)
class Score:
    votes: int
    radius_bp: int


def _slack(t, j, hit):
    if t is None:
        return -1
    limit = t.job
    while j:
        bit = j & -j
        limit = min(limit, t.stages[bit.bit_length() - 1])
        j ^= bit
    # If a hit holds up to integer r, a miss holds upon relaxing by
    # at most -r-1. The hit slack already includes strict/inclusive ties.
    return limit if hit else -limit - 1


def _scores(plan, screen):
    readings = {a: [dd._reading(row, plan.limits, a) for row in screen] for a in plan.arms[1:]}
    for j in range(plan.rule.all + 1):
        a = plan.rule.lookup(j)
        votes = 3
        radius = ranges.GAIN
        for arm in pilot.subsets(a):
            scores = sorted(_slack(t, j, arm == a) for t in readings[arm])
            votes = min(votes, sum(s >= 0 for s in scores))
            radius = min(radius, max(-1, scores[1]))
        yield Score(votes, radius)


@dataclass(frozen=True)
class Answer:
    """Only the returned masks are covered, even if some others would pass by themselves."""

    rule: dd.Rule
    covered: frozenset[int]
    radius_bp: int
    cost: int

    @property
    def complete(self) -> bool:
        return len(self.covered) == self.rule.all + 1

    def recommend(self, protected: int, radius_bp: int = 0) -> int:
        action = self.rule.lookup(protected)
        if type(radius_bp) is not int or radius_bp < 0:
            raise ValueError("Invalid numerical radius")
        return action if protected in self.covered and radius_bp <= self.radius_bp else 0


@dataclass(frozen=True)
class SequencePlan:
    base: dd.Plan
    fallback: bool
    scores: tuple[Score, ...]

    def __post_init__(self):
        if (
            self.base.rule.width > 8
            or len(self.scores) != self.base.rule.all + 1
            or type(self.scores) is not tuple
            or type(self.fallback) is not bool
            or self.fallback
            and self.base.rule.cases
            or self.fallback
            and self.scores[-1].votes >= 2
            or self.scores[self.first].votes < 2
        ):
            raise ValueError("Inconsistent pilot sequence")

    @property
    def first(self):
        return 0 if self.fallback else self.base.rule.all

    @property
    def choices(self):
        return tuple(j for j, s in enumerate(self.scores) if not self.fallback or s.votes >= 2)

    def groups(self):
        """Break no ties with confirmation or assessment information."""
        yield (self.first,)
        groups = defaultdict(list)
        for j in self.choices:
            if j != self.first:
                groups[self.scores[j]].append(j)
        for score in sorted(groups, reverse=True):
            yield tuple(groups[score])

    def confirm(self, rows: Sequence[pilot.Block], checks: Mapping[int, bool]) -> Answer:
        if len(rows) != self.base.design.n:
            raise ValueError("Need the full confirmation schedule")
        panel = dd.Panel(self.base, rows, checks)
        covered = set()
        k = self.base.design.k
        for group in self.groups():
            if not all(self._pass(panel, j, k) for j in group):
                break
            covered.update(group)
        radius = 0
        if len(covered) == self.base.rule.all + 1:
            radius = panel.level(k) - 1
            if radius < 0:
                raise ArithmeticError("Complete decision disagrees with compressed check")
        return Answer(self.base.rule, frozenset(covered), radius, self.base.cost)

    def _pass(self, panel, j, k):
        a = self.base.rule.lookup(j)
        return (
            panel.good[a]
            and panel.hits(a, j) >= k
            and all(panel.misses(t, j) >= k for t in pilot.subsets(a) if a != t)
        )


def freeze(
    screen: Sequence[pilot.Block], target: minimal.Target, rank: Sequence[int]
) -> SequencePlan | None:
    """Read three pilot rows, rank once and freeze the only nomination allowed."""
    if not isinstance(target, minimal.Target) or not 2 <= len(target.limits) <= 8:
        raise ValueError("Use 2 to 8 explicit deadlines")
    base = dd.plan(screen, target, rank)
    fallback = base is None
    if fallback:
        selected = pilot.nominate(screen, replace(target, local=False), rank, rule="separate")
        if not selected.mask:
            return None
        design = grades.design(
            selected.executions, 1 << selected.mask.bit_count(), 26 if len(rank) == 3 else 17
        )
        base = dd.Plan(
            dd.Rule(len(target.limits), selected.mask),
            tuple(target.limits),
            selected.tokens,
            selected.executions,
            design,
        )
    return SequencePlan(base, fallback, tuple(_scores(base, screen)))
