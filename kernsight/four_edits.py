"""Two separate fixed policies on complete, randomized four-edit observation tables.

One screens up to triples on one input and reserves 65 calls to confirm.
The other tests the entire release without screening. Do not select between
the two based on their fresh evidence.
"""

from __future__ import annotations

from . import grades, pilot, ranges
from .range_dispatch import Result


def _check(rows, order):
    rank = tuple(order)
    if len(rank) != 4 or len(rows) != 29 or len({r.token for r in rows}) != len(rows):
        raise ValueError("Need four distinct edits on 29 distinct matched requests")
    family = pilot.family(rank, 4)
    if any(set(b.valid) != {0, *family} for b in rows):
        raise ValueError("Missing bindings in four-edit table")
    return family


def _test(mask, rows, target, guard, paid):
    units = 1 << mask.bit_count()
    design = grades.design(paid, units, len(rows))
    spent = paid + design.n * units
    score = ranges.dense(ranges.Geometry.from_target(target), mask, rows[: design.n], design.k)
    reason = "insufficient" if score < 0 else "retained" if guard[mask] else "behavior"
    return Result(mask, score, reason, spent, spent)


def screen(rows, order, target, guard):
    family = _check(rows, order)
    screen = rows[0].restrict((0, *family[:-1]))
    cost = len(screen.order)
    for mask in family[:-1]:
        if all(screen.witness(mask, target, "separate")):
            return _test(mask, rows[1:], target, guard, cost)
    return Result(0, -1, "no_nominee", cost, cost)


def restore(rows, order, target, guard):
    return _test(_check(rows, order)[-1], rows, target, guard, 0)
