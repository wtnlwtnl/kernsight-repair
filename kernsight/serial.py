"""One release, a matched alarm and a rule tested on fresh random reversals.

This is a different estimand from the iid future-request experiment.
The order guarantee is for potential responses on the histories reached.
See docs/serial.md for the null assumptions and the proof of the rates.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction

from . import deadlines, grades, order_game, order_rule

WINDOWS = ((8, 8), (10, 11))
HORIZON = 24
# Worst risk of a timing overstatement after a timely first alarm.
# Recomputed from the common-coin game in scripts/serial_proof.py.
BANDS = (
    (15, Fraction(392, 8192)),
    (18, Fraction(2535095, 1 << 26)),
    (23, Fraction(1647524, 1 << 26)),
    (24, Fraction(1346509, 1 << 26)),
)


def price(t: int) -> Fraction:
    if type(t) is not int or not 8 <= t <= HORIZON:
        raise ValueError("Expected the first alarm between matched inputs 8 and 24")
    return next(p for end, p in BANDS if t <= end)


class Watch:
    """A one-shot monitor. The caller generates and validates each matched pair."""

    def __init__(self):
        self._history = []
        self.alarm = None

    def add(self, value: bool) -> int | None:
        if type(value) is not bool or self.alarm is not None or len(self._history) >= HORIZON:
            raise ValueError("Expected a Boolean before the first alarm and within 24 inputs")
        self._history.append(value)
        t = len(self._history)
        if any(t >= n and sum(self._history[-n:]) >= k for k, n in WINDOWS):
            self.alarm = t
        return self.alarm


def size(rule: deadlines.Rule) -> int:
    """Count boundary votes in the two-edit case without enumerating deadline subsets.

    A zero indicates that a complete rule cannot pass even the observed
    two-thirds criterion. Such a nomination is rejected before measuring.
    """
    if rule.default.bit_count() == 1:
        return 1
    if len({a for _, a in rule.cases}) != len(rule.cases):
        return 0
    if not rule.cases:
        return 3
    (u, _), *other = rule.cases
    if not other:
        forces = rule.width - u.bit_count()
        return 2 + 2 * forces
    ((v, _),) = other
    forces = rule.width - (u | v).bit_count() + (u & ~v).bit_count() * (v & ~u).bit_count()
    return 3 + 2 * forces


def design(t: int, columns: int) -> order_game.Design:
    """Use the same 52 confirmation calls after a 12- or 21-call pilot."""
    rate = price(t)
    if type(columns) is not int or columns < 1 or columns == 2:
        raise ValueError("One condition for a singleton or at least three for a pair")
    if columns == 1:
        m = 22 if t <= 18 else 23 if t <= 23 else 24
        return order_game.Design(26, 1, 19, m, rate, "serial-envelope")
    if columns == 3 and t <= 18 or columns == 4 and t <= 15:
        k = 11
    elif columns <= (16 if t <= 18 else 8):
        k = 12
    else:
        k = 13
    return order_game.Design(13, columns, k, 13, rate, "serial-envelope")


@dataclass(frozen=True)
class Report:
    plan: deadlines.Plan
    design: order_game.Design
    minimum: int
    valid: bool

    @property
    def level(self):
        if not self.valid:
            return 0
        return int(self.minimum >= self.design.average) + int(self.minimum >= self.design.opposite)

    def recommend(self, mask, *, opposite=False):
        if type(opposite) is not bool:
            raise ValueError("Choose a specific order claim")
        action = self.plan.rule.lookup(mask)
        return action if self.level >= 1 + int(opposite) else 0


def prepare(plan: deadlines.Plan, t: int):
    """Return a fixed order schedule, or None for incompatible pilot labels."""
    price(t)
    width = size(plan.rule)
    if width == 0:
        return None
    d = design(t, width)
    return replace(plan, design=grades.Design(d.n, d.average))


def confirm(plan, t, rows, guards, assignments):
    if prepare(plan, t) != plan or len(rows) != plan.design.n:
        raise ValueError("Need the complete prepared schedule for this alarm")
    for row, entry in zip(rows, assignments, strict=True):
        if (
            not isinstance(entry, order_rule.Orientation)
            or set(entry.first) != set(plan.arms)
            or row.order != entry.order
        ):
            raise ValueError("Expected precisely the assigned versions and order")
    d = design(t, size(plan.rule))
    panel = deadlines.Panel(plan, rows, guards)
    valid = all(panel.good[a] for a in plan.rule.outputs)
    low, high = 0, d.n + 1
    # At radius zero the predicates are monotone in the required count.
    # This also works when the deadline mask is too wide to enumerate.
    while high - low > 1:
        mid = (high + low) // 2
        if panel.complete(mid):
            low = mid
        else:
            high = mid
    return Report(plan, d, low, valid)
