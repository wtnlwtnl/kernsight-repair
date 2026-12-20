"""Upper-tail certificates when only rows of a given parity are independent.

The goal is an average of marginal vote probabilities on a specified,
dense schedule. No dependence restriction between the two parities.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from functools import lru_cache
from math import comb

from . import deadlines, grades

HALF = Fraction(1, 2)
ALPHA = Fraction(1, 20)
THRESHOLDS = {13: 12, 16: 14, 26: 21}


def counts(n: int, p: Fraction) -> tuple[Fraction, ...]:
    if type(n) is not int or n < 1 or not isinstance(p, Fraction) or not 0 <= p <= 1:
        raise ValueError("Positive integer length and exact probability required")
    return tuple(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(n + 1))


@lru_cache(maxsize=2048, typed=True)
def tails(n: int, mean: Fraction) -> tuple[Fraction, ...]:
    """Upper tails indexed from 0 to n+1, including the impossible event."""
    if not isinstance(mean, Fraction):
        raise TypeError("Use an exact mean")
    mass = counts(n, mean / n)
    out = [Fraction(0)] * (n + 2)
    for i in reversed(range(n + 1)):
        out[i] = out[i + 1] + mass[i]
    return tuple(out)


def component(n: int, mean: Fraction, need: int) -> Fraction:
    if not 0 <= mean <= n or not 0 <= need <= n + 1:
        raise ValueError("Invalid mean or split")
    if need == n + 1:
        return Fraction(0)
    if need - 1 < mean:
        return Fraction(1)
    # Hoeffding (1956), valid for unequal independent Bernoulli probabilities.
    return tails(n, mean)[need]


@dataclass(frozen=True)
class Interval:
    left: Fraction
    right: Fraction
    split: int
    bound: Fraction


def bounds(n: int, k: int, left: Fraction, right: Fraction) -> Interval:
    """One proof on the entire interval of upper means for the odd positions."""
    a, b = (n + 1) // 2, n // 2
    total = n * HALF
    if not total - b <= left <= right <= total:
        raise ValueError("Mean outside the allocation domain")
    upper, split = min(
        (component(a, right, i) + component(b, total - left, k + 1 - i), i)
        for i in range(max(0, k - b), min(k + 1, a + 1) + 1)
    )
    return Interval(left, right, split, min(Fraction(1), upper))


def validate(n: int, k: int, cells: tuple[Interval, ...], alpha: Fraction = ALPHA) -> None:
    if type(n) is not int or type(k) is not int or not (2 <= n and 1 <= k <= n):
        raise ValueError("Invalid horizon or cutoff")
    if not isinstance(alpha, Fraction) or not 0 < alpha < 1:
        raise ValueError("Need an exact error probability")
    cursor = n * HALF - n // 2
    for item in cells:
        if (
            item.left != cursor
            or item.right <= cursor
            or item.bound > alpha
            or item != bounds(n, k, item.left, item.right)
        ):
            raise ValueError("A mean interval is missing or its bound is incorrect")
        cursor = item.right
    if cursor != n * HALF:
        raise ValueError("Intervals miss the upper endpoint")


def cover(n: int, k: int, *, alpha: Fraction = ALPHA, max_depth: int = 18):
    """Bisect the allocation domain until certified, or report an inconclusive search."""
    if (
        type(n) is not int
        or type(k) is not int
        or type(max_depth) is not int
        or not (2 <= n and 1 <= k <= n)
        or max_depth < 0
        or not isinstance(alpha, Fraction)
        or not 0 < alpha < 1
    ):
        raise ValueError("Invalid horizon, cutoff, alpha or depth")
    out = []
    total = n * HALF
    todo = [(total - n // 2, total, 0)]
    while todo:
        lo, hi, depth = todo.pop()
        cell = bounds(n, k, lo, hi)
        if cell.bound <= alpha:
            out.append(cell)
            continue
        mid = (lo + hi) / 2
        if depth >= max_depth or bounds(n, k, mid, mid).bound > alpha:
            raise ValueError("No certificate found by this split procedure")
        todo.extend([(mid, hi, depth + 1), (lo, mid, depth + 1)])
    cells = tuple(out)
    validate(n, k, cells, alpha)
    return cells


def couple(n: int, k: int, x: Fraction | None = None):
    """Return a sparse joint distribution on counts with both binomial margins.

    Conditional on its count, choose each parity's successful positions uniformly.
    Each parity is then a product of Bernoulli marginals.
    """
    if type(n) is not int or type(k) is not int or not (2 <= n and 1 <= k <= n):
        raise ValueError("Invalid horizon or cutoff")
    a, b = (n + 1) // 2, n // 2
    odd = a * HALF if x is None else x
    if not isinstance(odd, Fraction):
        raise TypeError("Need an exact mean")
    even = n * HALF - odd
    first, second = list(counts(a, odd / a)), list(counts(b, even / b))
    result = {}

    def move(i, j):
        flow = min(first[i], second[j])
        first[i] -= flow
        second[j] -= flow
        if flow:
            result[i, j] = result.get((i, j), Fraction(0)) + flow

    # Match the smallest available X to the largest Y that can still help.
    j = b
    for i in range(a + 1):
        while first[i] and j >= 0 and i + j >= k:
            move(i, j)
            if not second[j]:
                j -= 1

    # Remaining mass must fall short of k.
    j = 0
    for i in range(a + 1):
        while first[i]:
            if j > b:
                raise ValueError("Inconsistent mass")
            move(i, j)
            if not second[j]:
                j += 1

    # Check the explicit witness against the discrete marginal bound.
    upper = min(
        tails(a, odd)[i] + tails(b, even)[k + 1 - i]
        for i in range(max(0, k - b), min(k + 1, a + 1) + 1)
    )
    score = sum((v for (i, j), v in result.items() if i + j >= k), Fraction(0))
    if any(first + second) or score != min(upper, Fraction(1)):
        raise ValueError("Transport does not attain the count bound")
    return score, result


@lru_cache(maxsize=3, typed=True)
def design(n: int) -> grades.Design:
    """Only return a certified sharp five-percent cutoff for a supported horizon."""
    if type(n) is not int or n not in THRESHOLDS:
        raise ValueError("Supported dense horizons are 13, 16 and 26")
    k = THRESHOLDS[n]
    cover(n, k)
    if couple(n, k - 1)[0] <= ALPHA:
        raise ValueError("Missing lower witness at one vote fewer")
    return grades.Design(n, k)


def robust(plan: deadlines.Plan) -> deadlines.Plan:
    """Apply before any confirmation measurements. Measure the complete row schedule."""
    target = design(plan.design.n)
    if target.k < plan.design.k:
        raise ValueError("This adapter must not relax a stricter existing threshold")
    return replace(plan, design=target)
