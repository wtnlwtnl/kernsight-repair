"""Simultaneous timing claims about the unmeasured complement of a uniform draw.

See docs/remaining.md. The pilot and all potential rows are fixed before sampling.
An output veto can reduce a level. The bound concerns timing votes only.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from math import comb

from .deadlines import Rule

ALPHA = Fraction(1, 20)
METHODS = ("union", "independent_of_width", "crossing")


def obligations(rule: Rule) -> int:
    """Count boundary columns without enumerating the power set of deadlines.

    Each uncovered set must leave every pilot cover. Each member of a minimal
    uncovered set must be the unique member leaving some particular cover.
    Thus identical signatures can be grouped and used at most once.
    """
    if rule.default.bit_count() == 1:
        return 1
    full = (1 << len(rule.cases)) - 1
    if not full:
        # The unique minimal uncovered set is the empty set.
        return 3
    counts = Counter(
        sum(1 << i for i, (mask, _) in enumerate(rule.cases) if not mask & (1 << j))
        for j in range(rule.width)
    )
    choices = sorted((tag, n) for tag, n in counts.items() if tag)

    def visit(start, reached, private):
        if reached == full:
            return 1
        total = 0
        for j in range(start, len(choices)):
            tag, copies = choices[j]
            extra = tag & ~reached
            if not extra or any(not x & ~tag for x in private):
                continue
            following = tuple(x & ~tag for x in private) + (extra,)
            total += copies * visit(j + 1, reached | tag, following)
        return total

    return 1 + len(rule.cases) + 2 * visit(0, 0, ())


def _positive(*values):
    if any(type(v) is not int or v < 1 for v in values):
        raise ValueError("Use positive integer sample, complement and column counts")


@lru_cache(maxsize=8192)
def _tail(n, m, count, need):
    return Fraction(
        sum(
            comb(count, j) * comb(n + m - count, n - j)
            for j in range(max(need, count - m), min(n, count) + 1)
        ),
        comb(n + m, n),
    )


@dataclass(frozen=True)
class Design:
    n: int
    m: int
    columns: int
    k: int
    error: Fraction
    s: int | None

    @property
    def possible(self):
        return self.k <= self.n


def bound(n: int, m: int, columns: int, k: int, *, method="crossing") -> Design:
    """Upper bound on reporting any unsupported timing level for the remaining m rows."""
    _positive(n, m, columns, k)
    if method not in METHODS or k > n + 1:
        raise ValueError("Invalid bound or cutoff")
    if k == n + 1:
        return Design(n, m, columns, k, Fraction(0), None)
    u = m // 2
    if method == "union":
        error = min(Fraction(1), columns * _tail(n, m, u + k, k))
        s = None
    else:
        start = u + n if method == "independent_of_width" else u + k
        error, s = min(
            (_tail(n, m, x, k) + (columns - 1) * _tail(n, m, x + 1, x + 1 - u), x)
            for x in range(start, u + n + 1)
        )
    return Design(n, m, columns, k, error, s)


def design(n: int, m: int, columns: int, *, method="crossing") -> Design:
    """Smallest fixed k with the specified bound at most 5%, or n+1 to abstain."""
    _positive(n, m, columns)
    lo, hi = 0, n + 1
    # Compare k to k+1 using nested prefixes of the same ordering.
    # Every retained s costs weakly less. Moving the omitted endpoint
    # u+k to u+k+1 also costs weakly less: each prefix gains one row
    # while both required sample counts rise by one.
    while lo + 1 < hi:
        k = (lo + hi) // 2
        if bound(n, m, columns, k, method=method).error <= ALPHA:
            hi = k
        else:
            lo = k
    return bound(n, m, columns, hi, method=method)
