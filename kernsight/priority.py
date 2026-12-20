"""Protect one pilot-selected tolerance without losing the serial range.

Choose a Priority before any confirmation launch and use it once. All
post-run queries refer to the same returned order_range.Report.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from . import order_range, ranges, serial


def price(t: int) -> Fraction:
    rate = order_range.price(t)
    return Fraction(3326845, 1 << 26) if t <= 15 else rate


@dataclass(frozen=True)
class Priority:
    radius_bp: int

    def __post_init__(self):
        if type(self.radius_bp) is not int or not 1 <= self.radius_bp <= ranges.GAIN:
            raise ValueError("Preselect one radius from 1 through 2,000 basis points")

    def cutoff(self, t: int, columns: int) -> int:
        """Votes required at the preferred point, subject to nominal approval."""
        d = serial.design(t, columns)
        grid = order_range.grid(t, columns)
        if columns == 1:
            if t <= 15:
                return 20
            return min(k for step, k in grid if self.radius_bp % step == 0)
        if columns <= 4 or grid[0][1] == 12:
            return 11
        if d.average == 13:
            return 12 if t == 24 else 11
        if t <= 18:
            return 12 if columns <= 15 else 13
        return 12 if t < 24 or columns == 5 else 13

    def endpoint(self, t: int, columns: int, scores) -> int:
        """Use only on a nominal pass. 'scores' are joint row endpoints."""
        if len(scores) != serial.design(t, columns).n:
            raise ValueError("Wrong number of scores for the serial trial")
        radii = order_range.endpoint(scores, order_range.grid(t, columns))
        if sum(v >= self.radius_bp for v in scores) >= self.cutoff(t, columns):
            return max(radii, self.radius_bp)
        return radii

    def confirm(self, plan, t, rows, guards, assignments) -> order_range.Report:
        initial = order_range.confirm(plan, t, rows, guards, assignments)
        if not initial.nominal.level:
            return initial
        radius = self.endpoint(t, initial.nominal.design.columns, initial.scores)
        return order_range.Report(initial.nominal, radius, initial.scores)
