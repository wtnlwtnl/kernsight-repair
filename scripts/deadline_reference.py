"""Independent, finite-mask reference for small jobs used in the paper.

No use of the fast method's slack, rule lookup, bitset intersections,
or optimality routines. Thresholds are checked by integer multiplication.
"""

from __future__ import annotations

from collections import Counter
from functools import lru_cache


def _covers(value, bound, radius):
    a, b = bound.as_integer_ratio()
    return 15000 * b * value <= (15000 - radius) * a


class Reference:
    def __init__(self, plan, rows, guard):
        self.plan = plan
        self.width = len(plan.limits)
        if self.width > 10:
            raise ValueError("Enumerating at most ten binary stages")
        self.masks = range(1 << self.width)
        self.maximum = self.masks.stop - 1
        self.arms = plan.arms[1:]
        self.rows = rows
        self.valid = {a: sum(x.valid[a] for x in rows) for a in self.arms}
        self.clean = {a: guard[a] and self.valid[a] == len(rows) for a in self.arms}
        self._histogram = lru_cache(maxsize=40)(self.histogram)
        self.choices = {
            j: next(
                (a for d, a in plan.rule.cases if (j | d) == d),
                self.arms[0],
            )
            for j in self.masks
        }

    def histogram(self, a, signed):
        """Count hits at each exact stage mask, then sum over all containing masks."""
        limits = self.plan.limits
        counts = [0] * len(self.masks)
        for row in self.rows:
            values = row.elapsed[a]
            if (
                not row.valid[a]
                or sum(values) * 10000 >= (8000 - signed) * sum(row.elapsed[0])
                or not _covers(sum(values), sum(limits), signed)
            ):
                continue
            d = sum(2**i for i, t in enumerate(values) if _covers(t, limits[i], signed))
            counts[d] += 1
        for bit in range(self.width):
            for j in self.masks:
                if not j & (1 << bit):
                    counts[j] += counts[j + (1 << bit)]
        return counts

    def facts(self, a, j, radius):
        yield self._histogram(a, radius)[j]
        for b in self.arms:
            if (b | a) == a and b != a:
                yield self.valid[b] - self._histogram(b, -radius)[j]

    def check(self, k, radius=0, *, constant=False, endpoints=False):
        masks = (0, self.maximum) if endpoints else self.masks
        for j in masks:
            a = self.arms[0] if constant else self.choices[j]
            if not self.clean[a] or min(self.facts(a, j, radius)) < k:
                return False
        return True

    def eligible(self, k):
        """Assignments that admit some action in the full, measured subset family."""
        return sum(
            any(self.clean[a] and min(self.facts(a, j, 0)) >= k for a in self.arms)
            for j in self.masks
        )

    def verify(self, direct, k, level, *, constant=False):
        """Check every assignment at the endpoint and demonstrate failure one step beyond."""
        a = self.arms[0]
        anchor = self.clean[a] and min(self.facts(a, self.maximum, 0)) >= k
        if (
            anchor != (level >= 0)
            or anchor != direct.anchor(k)
            or self.check(k, constant=constant) != (level >= 1)
        ):
            raise ValueError("Reference and compressed rule disagree at nominal thresholds")
        for r in {500, level - 1, level}:
            if 0 <= r <= 2000 and self.check(k, r, constant=constant) != (level >= r + 1):
                raise ValueError("Reference and returned radius disagree")

    def audit(self, radius):
        """Identify the strongest objection, plus all observed discrepancies per mask."""
        counts = Counter()
        for j in self.masks:
            a = self.choices[j]
            hits, *misses = self.facts(a, j, radius)
            if not self.clean[a]:
                counts["output"] += 1
            elif 2 * hits < len(self.rows):
                counts["insufficient"] += 1
            elif 2 * hits == len(self.rows):
                counts["hit_tie"] += 1
            elif any(
                self.clean[b] and 2 * self._histogram(b, -radius)[j] > len(self.rows)
                for b in self.arms
                if b != a and (b | a) == a
            ):
                counts["smaller"] += 1
            elif any(2 * m <= len(self.rows) for m in misses):
                if any(
                    self.valid[b] < len(self.rows) or not self.clean[b]
                    for b in self.arms
                    if b != a and (b | a) == a
                ):
                    counts["unknown"] += 1
                else:
                    counts["miss_tie"] += 1
            else:
                counts["supported"] += 1
        return dict(counts)
