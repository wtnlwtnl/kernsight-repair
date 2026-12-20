"""Range claims for a serial reversal trial. No new measurements or independence of rows.

Positive radii require *joint* witnesses in the same request. The original,
possibly stronger opposite-order report still applies only at radius zero.
The largest qualifying radius also supports every smaller radius.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from . import deadlines, ranges, serial


def price(t: int) -> Fraction:
    """Conditional bound after the alarm. See scripts/order_range_proof.py."""
    serial.price(t)  # Validate the horizon even for the first band.
    if t <= 15:
        return Fraction(3309295, 1 << 26)
    return serial.price(t) + Fraction(9020, 1 << 26)


def grid(t: int, columns: int) -> tuple[tuple[int, int], ...]:
    """Each (step size in bp, votes) includes all positive multiples up to 2,000."""
    serial.design(t, columns)
    if columns == 1:
        return ((500, 20), (1, 21)) if t <= 15 else ((100, 21), (1, 22))
    cap = 16 if t <= 15 else 12 if t <= 18 else 4
    return ((1, 12 if columns <= cap else 13),)


def endpoint(scores, menu):
    """A coarser increment can pass even if an intervening finer test fails."""
    ranked = sorted(scores, reverse=True)
    if not ranked or any(type(r) is not int or not -1 <= r <= ranges.GAIN for r in ranked):
        raise ValueError("Invalid joint radii")
    if not menu:
        raise ValueError("Empty grid")
    best = 0
    for step, count in menu:
        if (
            type(step) is not int
            or step < 1
            or ranges.GAIN % step
            or type(count) is not int
            or not 1 <= count <= len(ranked)
        ):
            raise ValueError("Invalid step or vote cutoff")
        best = max(best, ranked[count - 1] // step * step)
    return best


def joint_radius(plan, row, guards):
    """Last grid point passing *all* conditions in one row. No deadline enumeration."""
    panel = deadlines.Panel(plan, (row,), guards)
    lo, hi = -1, ranges.GAIN + 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if panel.complete(1, mid):
            lo = mid
        else:
            hi = mid
    return lo


@dataclass(frozen=True)
class Report:
    nominal: serial.Report
    radius_bp: int
    scores: tuple[int, ...]

    def recommend(self, mask, radius_bp=0, *, opposite=False):
        if type(radius_bp) is not int or not 0 <= radius_bp <= ranges.GAIN:
            raise ValueError("Invalid radius in basis points")
        if opposite and radius_bp:
            raise ValueError("Only the nominal limits have an opposite-order test")
        arm = self.nominal.recommend(mask, opposite=opposite)
        return arm if self.radius_bp >= radius_bp else 0


def confirm(plan, t, rows, guards, assignments):
    """Apply to the same preassigned serial trial. Never try an alternative rule."""
    initial = serial.confirm(plan, t, rows, guards, assignments)
    scores = tuple(joint_radius(plan, row, guards) for row in rows)
    radius = endpoint(scores, grid(t, initial.design.columns)) if initial.level else 0
    return Report(initial, radius, scores)
