"""Partial coverage between an all-deadline decision and a complete rule.

Freeze positive integer waiver weights together with the pilot plan.
Confirmation requires the dense matched schedule. The resulting budget
covers every deadline choice whose omitted stages cost at most that much.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from . import deadlines as dd
from . import pilot


def _uncovered(masks: Iterable[int], covers: tuple[int, ...], required: int) -> Iterable[int]:
    """Yield sufficient intersections, possibly omitting subsets of emitted ones.

    After each distinct mask, partial stores the maximum number of rows
    giving each exact uncovered intersection, unless we already have a
    superset meeting the cutoff. Additional rows only remove deadlines.
    """
    if type(required) is not int or required < 1:
        raise ValueError("Expected a positive number of rows")
    partial: dict[int, int] = {}
    for mask, count in Counter(m for m in masks if m >= 0).most_common():
        if any(dd.within(mask, label) for label in covers):
            continue
        if count >= required:
            yield mask
            continue
        next_counts = {mask: count}
        for previous, support in partial.items():
            both = previous & mask
            if any(dd.within(both, label) for label in covers):
                continue
            total = support + count
            if total >= required:
                yield both
            else:
                next_counts[both] = max(next_counts.get(both, 0), total)
        for value, support in next_counts.items():
            partial[value] = max(partial.get(value, 0), support)


@dataclass(frozen=True)
class Limit:
    """One obligation at the first extension that lacks evidence."""

    cost: int
    protected: int
    edit: int
    condition: str


@dataclass(frozen=True)
class Budget:
    plan: dd.Plan
    weights: tuple[int, ...]

    def __post_init__(self):
        if (
            type(self.weights) is not tuple
            or len(self.weights) != self.plan.rule.width
            or any(type(x) is not int or x <= 0 for x in self.weights)
        ):
            raise ValueError("Specify one positive integer weight per stage")

    @classmethod
    def unit(cls, plan: dd.Plan) -> Budget:
        return cls(plan, (1,) * plan.rule.width)

    def cost(self, protected: int) -> int:
        if type(protected) is not int or not 0 <= protected <= self.plan.rule.all:
            raise ValueError("Unknown protected set")
        if self.weights.count(1) == len(self.weights):
            return self.plan.rule.width - protected.bit_count()
        return sum(w for i, w in enumerate(self.weights) if not protected & (1 << i))

    def _limits(self, panel: dd.Panel, k: int) -> Iterable[Limit]:
        rule = self.plan.rule
        for mask, action in ((rule.all, rule.default), *rule.cases):
            if not panel.good[action]:
                yield Limit(self.cost(mask), mask, action, "output")
            elif panel.hits(action, mask) < k:
                yield Limit(self.cost(mask), mask, action, "hits")
        labels = tuple(mask for mask, _ in rule.cases)
        for a in panel.arms[1:]:
            non_misses = (rule.all if t is None else t.passed(0) for t in panel.observed[a])
            for mask in _uncovered(non_misses, labels, panel.n + 1 - k):
                yield Limit(self.cost(mask), mask, a, "misses")

    def first_gap(self, panel: dd.Panel, k: int) -> Limit | None:
        """Compute the cheapest violation, also for separate descriptive assessments."""
        if panel.rule != self.plan.rule or type(k) is not int or not 1 <= k <= panel.n:
            raise ValueError("Wrong panel or cutoff")
        return min(
            self._limits(panel, k),
            key=lambda x: (x.cost, x.protected, x.edit, x.condition),
            default=None,
        )

    def confirm(self, rows: Sequence[pilot.Block], checks: Mapping[int, bool]) -> Decision:
        """Apply one frozen ordering. Do not select budgets by trying different weights."""
        if len(rows) != self.plan.design.n:
            raise ValueError("Need the full confirmation horizon")
        panel = dd.Panel(self.plan, rows, checks)
        k = self.plan.design.k
        gap = self.first_gap(panel, k)
        if gap is None:
            level = panel.level(k)
            if level < 1:
                raise ArithmeticError("Complete decisions disagree")
            return Decision(self, sum(self.weights), level - 1, None)
        return Decision(self, gap.cost - 1, 0, gap)


@dataclass(frozen=True)
class Decision:
    request: Budget
    allowance: int
    radius_bp: int
    limiting: Limit | None

    @property
    def complete(self) -> bool:
        return self.limiting is None

    def recommend(self, protected: int, radius_bp: int = 0) -> int:
        """Return zero whenever the requested waiver or numerical range is not covered."""
        if type(radius_bp) is not int or radius_bp < 0:
            raise ValueError("Invalid numerical radius")
        if self.request.cost(protected) > self.allowance or radius_bp > self.radius_bp:
            return 0
        return self.request.plan.rule.lookup(protected)
