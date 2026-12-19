"""Extremal bounds for a fixed-horizon range decision. No selection or timing imports."""

from __future__ import annotations

from collections.abc import Sequence
from math import comb

from . import ranges

Table = Sequence[Sequence[int]]


def least_favorable(n: int, x: int) -> tuple[int, int]:
    """Numerator and denominator of the forced false-claim probability. See docs/optimality."""
    if not 0 <= x <= n or n == 0:
        raise ValueError("Expected a valid count")
    return sum(comb(n, i) for i in range(x, n + 1)), 2**n


def validate(rows, k, veto, last):
    if (
        not rows
        or not rows[0]
        or last < 0
        or any(len(r) != len(rows[0]) for r in rows)
        or any(not -1 <= x <= last for r in rows for x in r)
        or len(veto) != len(rows)
        or any(r[0] != -1 for r, v in zip(rows, veto, strict=True) if v)
        or not 1 <= k <= len(rows)
    ):
        raise ValueError("Invalid ordinal table")


def certificate(rows: Table, k: int, veto: Sequence[bool], last=ranges.LAST) -> int:
    """Fewest witnesses forcing the final level if one could choose them in hindsight.

    Count one required control per covered row. Includes nominee validity. No pilot cost.
    """
    validate(rows, k, veto, last)
    if any(veto):
        return 2
    n, m = len(rows), len(rows[0])
    columns = list(zip(*rows, strict=True))
    stats = [ranges.kth(c, k) for c in columns]
    z = min(stats)
    if z < 0:
        return 2 * (n - k + 1)
    cost = n * 2 + (m - 1) * k
    if z == last or z == stats[0]:
        return cost
    most_ties = max(c.count(z) for c, s in zip(columns, stats, strict=True) if s == z)
    return cost - k + max(k, n - k + 1, n + 1 - most_ties)


def compulsory(rows: Table, k: int, veto: Sequence[bool], last=ranges.LAST):
    """Return indices forced by the *dense* past, independently of online omissions.

    A returned entry j must be observed on this row by any exact one-pass schedule
    that fixes the observation set before viewing any part of that row.
    """
    validate(rows, k, veto, last)
    n, m = len(rows), len(rows[0])
    past = [[] for _ in range(m)]
    result = []
    stopped = False
    for i, (row, bad) in enumerate(zip(rows, veto, strict=True)):
        if stopped:
            result.append(())
            continue
        missing = n - i
        u = min(ranges.kth(col + [last] * missing, k) for col in past)
        if u < 0:
            result.append(())
            stopped = True
            continue
        cells = [0]
        for j in range(1, m):
            # h is a threshold for which this very next observation is pivotal.
            h = 1 + ranges.kth(past[j] + [-1] * missing, k)
            if h <= u:
                future = k - 1 - sum(value >= h for value in past[j])
                if not 0 <= future < missing:
                    raise ValueError("No pivotal completion")
                cells.append(j)
        result.append(tuple(cells))
        for col, value in zip(past, row, strict=True):
            col.append(value)
        stopped = bad
    return tuple(result)
