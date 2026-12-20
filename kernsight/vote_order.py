"""Exact one-sided runs test and consecutive samples of a fixed confirmation table."""

from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
from math import comb

from .redraw import Ballots, Ways


@lru_cache(maxsize=1024)
def run_distribution(m, a):
    """Counts indexed by number of maximal strings of constant binary values."""
    if type(m) is not int or type(a) is not int or not (0 <= a <= m and m > 0):
        raise ValueError("Invalid sequence counts")
    b = m - a
    out = [0] * (m + 1)
    if min(a, b) == 0:
        out[1] = 1
    else:
        for j in range(1, min(a, b) + 1):
            left, right = comb(a - 1, j - 1), comb(b - 1, j - 1)
            out[2 * j] = 2 * left * right
            if 2 * j < m:
                out[2 * j + 1] = comb(a - 1, j) * right + left * comb(b - 1, j)
    if sum(out) != comb(m, a):
        raise ArithmeticError("Incomplete run distribution")
    return tuple(out)


def few_runs(panel: Ballots):
    """The first column with fewest votes, using no order information to break ties."""
    j = max(range(len(panel.against)), key=lambda i: panel.against[i].bit_count())
    f = panel.against[j]
    runs = 1 + ((f ^ (f >> 1)) & ((1 << (panel.size - 1)) - 1)).bit_count()
    dist = run_distribution(panel.size, panel.minimum)
    if not dist[runs]:
        raise ArithmeticError("Impossible observed run count")
    return j, runs, Fraction(sum(dist[: runs + 1]), sum(dist))


def windows(panel: Ballots, n, k, *, circular=False) -> Ways:
    if not (
        type(n) is int and type(k) is int and type(circular) is bool and 1 <= k <= n <= panel.size
    ):
        raise ValueError("Invalid window")
    count = panel.size if circular else panel.size - n + 1
    if not panel.eligible:
        return Ways(0, count)
    passed = 0
    mask = (1 << n) - 1
    full = (1 << panel.size) - 1
    for _ in range(count):
        if not mask & panel.veto and all(
            (mask & against).bit_count() <= n - k for against in panel.against
        ):
            passed += 1
        mask = ((mask << 1) & full) | (mask >> (panel.size - 1))
    return Ways(passed, count)


def holm(p_values):
    """Adjusted p-values in original order. All entries in this study are exact."""
    if not p_values or any(not isinstance(p, Fraction) or not 0 <= p <= 1 for p in p_values):
        raise ValueError("Use exact probabilities")
    ordered = sorted(range(len(p_values)), key=p_values.__getitem__)
    output = [Fraction(1)] * len(ordered)
    value = Fraction(0)
    for i, j in enumerate(ordered):
        value = min(Fraction(1), max(value, (len(ordered) - i) * p_values[j]))
        output[j] = value
    return output
