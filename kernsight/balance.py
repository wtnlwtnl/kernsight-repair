"""Explain why two stage deadlines can force a second edit together.

The algebra is a necessary condition on common timing rows. It cannot
establish a repair, generate a new policy or suggest waiving a deadline.
See docs/balance.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations

from . import deadlines

SCALE = 10_000


def corners(bp):
    """Hard saving and multiplier for an archived level, as exact fractions."""
    if type(bp) is not int or not 0 <= bp <= 2_000:
        raise ValueError("Expected a radius in 0..2000 basis points")
    return Fraction(2_000 + bp, SCALE), Fraction(15_000 - bp, SCALE)


def ceiling(bp):
    gain, c = corners(bp)
    return c * (1 - 2 * gain) / (1 - gain)


def crossing_pairs(rule: deadlines.Rule):
    """Return each minimal two-stage trigger and the edits serving its two parts."""
    if not isinstance(rule, deadlines.Rule):
        raise TypeError("Expected a complete deadline rule")
    if rule.default.bit_count() != 2:
        return ()
    result = []
    for i, j in combinations(range(rule.width), 2):
        a, b = rule.lookup(1 << i), rule.lookup(1 << j)
        if (
            a != rule.default
            and b != rule.default
            and rule.lookup((1 << i) | (1 << j)) == rule.default
        ):
            result.append((i, j, a, b))
    return tuple(result)


@dataclass(frozen=True)
class Totals:
    installed: int
    first: int
    second: int
    both: int
    reference: Fraction

    def __post_init__(self):
        if any(
            type(t) is not int or t <= 0
            for t in (self.installed, self.first, self.second, self.both)
        ):
            raise ValueError("Positive integer timings required")
        if not isinstance(self.reference, Fraction) or self.reference <= 0:
            raise ValueError("Use a positive rational reference")

    @property
    def residual(self):
        return self.first + self.second - self.installed - self.both

    @property
    def gap(self):
        return abs(self.first - self.second)

    def shifted(self, *, restore=False, additive=False):
        base = self.reference if restore else self.both
        return base + self.gap + (0 if additive else self.residual)

    def feasible(self, bp, *, restore=False, additive=False, free_time=False):
        h = self.shifted(restore=restore, additive=additive)
        if free_time:
            return h < self.reference * ceiling(bp)
        gain, c = corners(bp)
        return h < (1 - 2 * gain) * self.installed and h <= 2 * c * self.reference - self.installed

    def direct(self, bp):
        gain, c = corners(bp)
        return all(
            t < (1 - gain) * self.installed and t <= c * self.reference
            for t in (self.first, self.second)
        )


def witnesses(plan, rows, k, radius):
    """Row accounting on an already supported rule at one specified radius.

    The caller independently checks the policy, guards and full panel.
    """
    rule = plan.rule
    pairs = crossing_pairs(rule)
    n = len(rows)
    if not pairs or type(k) is not int or not n // 2 < k <= n:
        raise ValueError("Need a crossing and a strict majority")
    i, j, a, b = pairs[0]
    if a == b:
        raise ValueError("The two labels must be distinct")
    ab = a | b
    reference = Fraction(sum(plan.limits)) * 2 / 3
    caps = [Fraction(v) for v in plan.limits]
    gain, c = corners(radius)
    tests = {
        "actual": {},
        "reference": {"restore": True},
        "additive": {"additive": True},
        "both": {"restore": True, "additive": True},
    }
    counts = {key: 0 for key in ("jobs", "four", "five", "fast", "negative", "lower_gap")}
    passes = [0] * 5
    shifted = {name: {"fixed": 0, "free": 0} for name in tests}
    for row in rows:
        if not all(row.valid[x] for x in (0, a, b, ab)):
            raise ValueError("Every returned action and the control must be valid")
        t = Totals(*(sum(row.elapsed[x]) for x in (0, a, b, ab)), reference)
        at_both = (1 << i) | (1 << j)

        def hit(mask, stages, *, easy=False, t=t, elapsed=row.elapsed):
            values = elapsed[mask]
            g, f = (Fraction(2, 5) - gain, 3 - c) if easy else (gain, c)
            return (
                sum(values) < (1 - g) * t.installed
                and sum(values) <= f * t.reference
                and all(
                    3 * Fraction(v) <= 2 * f * bound
                    for idx, (v, bound) in enumerate(zip(values, caps, strict=True))
                    if stages & (1 << idx)
                )
            )

        flags = (
            hit(a, 1 << i),
            hit(b, 1 << j),
            not hit(a, at_both, easy=True),
            not hit(b, at_both, easy=True),
            hit(ab, at_both),
        )
        passes = [x + y for x, y in zip(passes, flags, strict=True)]
        joint = t.direct(radius)
        if joint != t.feasible(radius) or joint != (hit(a, 0) and hit(b, 0)):
            raise ArithmeticError("Row identity disagrees")
        counts["four"] += all(flags[:4])
        counts["five"] += all(flags)
        if not joint:
            continue
        counts["jobs"] += 1
        counts["fast"] += t.both < reference
        counts["negative"] += t.residual < 0
        counts["lower_gap"] += 8 * t.gap < reference
        for name, opts in tests.items():
            fixed = t.feasible(radius, **opts)
            free = t.feasible(radius, free_time=True, **opts)
            if fixed and not free:
                raise ArithmeticError("The tent bound failed")
            shifted[name]["fixed"] += fixed
            shifted[name]["free"] += free
    if min(passes) < k or shifted["actual"]["free"] != counts["jobs"]:
        raise ValueError("Insufficient timing support for crossing")
    for m, name in ((2, "jobs"), (4, "four"), (5, "five")):
        if counts[name] < m * k - (m - 1) * n:
            raise ArithmeticError("Intersection bound failed")
    return {
        "n": n,
        "k": k,
        "radius": radius,
        "chosen": [i, j, a, b],
        "counts": counts,
        "conditions": passes,
        "substitutions": shifted,
    }
