"""One common fair ordering bit per request, with arbitrary dependence on prior orders.

A claim concerns the potential votes at histories actually reached. It does not
concern a rerun under a different sequence of histories. There are two targets:
a majority over both orders, then a majority on the unobserved orders alone.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from itertools import combinations_with_replacement, groupby, product
from math import comb


def _check(n: int, k: int, width: int = 1) -> None:
    if any(type(x) is not int for x in (n, k, width)) or not n // 2 < k <= n or width < 1 or n <= 0:
        raise ValueError("Need a strict majority threshold and positive column count")


def crossing(t: int, d: int) -> Fraction:
    """Probability a simple fair walk reaches d by t; use reflection at the first hit."""
    if type(t) is not int or type(d) is not int or t < 0 or d < 1:
        raise ValueError("Invalid time or barrier")
    return Fraction(
        sum(comb(t, j) * (1 + int(2 * j > t + d)) for j in range((t + d + 1) // 2, t + 1)), 1 << t
    )


def single(n: int, k: int, *, opposite: bool = False) -> Fraction:
    """Sharp probability of passing despite a false majority for one fixed condition."""
    _check(n, k)
    if opposite:
        u = n // 2
        return crossing(2 * n - k - u, k - u)
    return crossing(n, 2 * k - n)


def elementary(n: int, k: int, width: int, *, opposite: bool = False) -> Fraction:
    """Use a union over conditions except that unanimity admits a shared bound."""
    _check(n, k, width)
    q = single(n, k, opposite=opposite)
    return q if k == n else min(Fraction(1), width * q)


# State of a condition, measured at one node of the unknown order tree.
# a = visible failures still allowed for the first report.
# b = additional failures across the two orders needed to make its claim false.
Column = tuple[int, int]
State = tuple[Column, ...]


@cache
def _transitions(multiplicities: tuple[int, ...]):
    """All four potential vote pairs, quotienting equal columns and coin symmetry."""
    # control 0: both hit; 1: neither hits; 2: hit only on heads; 3: hit only on tails
    options = [combinations_with_replacement(range(4), m) for m in multiplicities]
    plans = []
    for chosen in product(*options):
        # Swapping heads with tails everywhere exchanges the two branches.
        deltas = (part.count(2) - part.count(3) for part in chosen)
        if next((d for d in deltas if d), 0) < 0:
            continue
        plans.append(tuple(label for part in chosen for label in part))
    return plans


def exact_count(n: int, k: int, width: int, *, strong: int | None = None) -> int:
    """Maximum number of erroneous leaves on an unrestricted binary tree.

    All width conditions have to pass to make a report. At threshold k
    the target is an order-average majority in each column. Optionally
    at 'strong' require the opposite-order majority too. Columns share
    one bit. Their potential votes may be arbitrary functions of the past.
    The bound is sharp in this enlarged game. Timing masks can impose
    additional relations. Exponential in width; use for small designs.
    """
    _check(n, k, width)
    if strong is not None and (type(strong) is not int or not k <= strong <= n):
        raise ValueError("Invalid opposite-order cutoff")
    f = n - k
    delta = 0 if strong is None else strong - k
    margin = n // 2 - f

    def simplify(r: int, state: State, possible: bool) -> int:
        if any(a < 0 for a, _ in state):
            return 0
        # Keep this flag even after dropping clauses that can no longer be false.
        eligible = possible and all(a >= delta for a, _ in state)
        kept = []
        for a, b in state:
            # Further missed votes needed in the *other* orientation.
            h = b - margin - a
            if b <= 2 * min(a, r) or eligible and h <= min(a - delta, r):
                return 1 << r
            if b > r + min(a, r) and (not eligible or h > r):
                continue
            kept.append((a, b))
        if not kept:
            return 0
        return visit(r, tuple(sorted(kept)), eligible)

    @cache
    def visit(r: int, state: State, eligible: bool) -> int:
        best = 0
        mult = tuple(len(tuple(part)) for _, part in groupby(state))
        for chosen in _transitions(mult):
            heads = []
            tails = []
            for (a, b), label in zip(state, chosen, strict=True):
                if label == 0:
                    heads.append((a, b))
                    tails.append((a, b))
                elif label == 1:
                    if not a:
                        break
                    heads.append((a - 1, b - 2))
                    tails.append((a - 1, b - 2))
                else:
                    heads.append((a - int(label == 3), b - 1))
                    tails.append((a - int(label == 2), b - 1))
            else:
                x = simplify(r - 1, tuple(heads), eligible)
                y = simplify(r - 1, tuple(tails), eligible)
                best = max(best, x + y)
                if best == 1 << r:
                    break
        return best

    result = simplify(n, ((f, n),) * width, strong is not None)
    visit.cache_clear()
    return result


def exact(n: int, k: int, width: int, *, strong: int | None = None) -> Fraction:
    return Fraction(exact_count(n, k, width, strong=strong), 1 << n)


@dataclass(frozen=True)
class Design:
    n: int
    columns: int
    average: int
    opposite: int
    risk: Fraction
    method: str

    def level(self, counts: tuple[int, ...]) -> int:
        if len(counts) != self.columns or any(
            type(x) is not int or not 0 <= x <= self.n for x in counts
        ):
            raise ValueError("One vote count per frozen condition required")
        least = min(counts)
        return int(least >= self.average) + int(least >= self.opposite)


def design(n: int, columns: int) -> Design:
    """Joint 5% guarantee for the nominal three-stage pilot, per selected trial."""
    _check(n, n, columns)
    return _design(n, columns)


@cache
def _design(n: int, columns: int) -> Design:
    if n == 26 and columns == 1:
        k, strong = 19, 22
        bound = exact(n, k, columns, strong=strong)
        method = "tree"
    elif n == 13 and 3 <= columns <= 10:
        k = 11 if columns <= 4 else 12
        strong = 13
        if columns <= 4:
            bound = exact(n, k, columns, strong=strong)
            method = "tree"
        else:
            bound = elementary(n, k, columns) + elementary(n, strong, columns, opposite=True)
            method = "union-and-unanimity"
    else:
        raise ValueError("Expected a three-stage confirmation schedule")
    if bound > Fraction(1, 20):
        raise AssertionError("Incompatible order design")
    return Design(n, columns, k, strong, bound, method)
