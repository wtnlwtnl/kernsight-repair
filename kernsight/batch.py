"""Fixed-roster selection of timing reports. See docs/batch.md for the error unit.

An entry is an ordered list of endpoints, one per attained vote count.
There is no requirement of independence across reports. The evidence model,
menu, roster and allocation must be chosen without inspecting these votes.
"""

from __future__ import annotations

import itertools
from fractions import Fraction
from functools import lru_cache
from math import ceil, comb

METHODS = ("point", "bonferroni", "harmonic", "strongest", "spread", "filled")
CONTROLLED = METHODS[1:]
ALPHA = Fraction(1, 20)


def positive(x):
    if type(x) is not int or x <= 0:
        raise ValueError("Positive integer required")
    return x


@lru_cache(maxsize=128, typed=True)
def harmonic(size):
    return sum((Fraction(1, i) for i in range(1, positive(size) + 1)), Fraction())


@lru_cache(maxsize=256, typed=True)
def envelope(n, model, levels=1):
    """Integer numerators for at least k votes on some false level, k=0..n+1.

    iid uses the first false level. serial uses one joint vote per row
    over common orientations, with up to levels selectable radii.
    """
    positive(n)
    positive(levels)
    if model not in ("iid", "serial"):
        raise ValueError("Choose iid or serial")
    multiplicity = [comb(n, h) for h in range(n + 1)]
    out = [1 << n] * (n // 2 + 1)
    for k in range(n // 2 + 1, n + 1):
        if model == "iid":
            out.append(sum(multiplicity[k:]))
        else:
            d = 2 * k - n
            out.append(
                sum(min(multiplicity[h], levels * multiplicity[h - d]) for h in range(d, n + 1))
            )
    out.append(0)
    if any(a < b for a, b in itertools.pairwise(out)):
        raise ArithmeticError("Envelope is not monotone")
    return tuple(out)


def cost(size, required, tail):
    """Upper bound on the expected false fraction. size+1 encodes no offer."""
    positive(size)
    n = len(required) - 1
    if n < 1 or len(tail) != n + 2 or tail[0] != 1 << n or tail[-1] != 0:
        raise ValueError("Wrong envelope dimension")
    if (
        any(type(r) is not int or not 1 <= r <= size + 1 for r in required)
        or any(r < s for r, s in itertools.pairwise(required))
        or required[n // 2] <= size
    ):
        raise ValueError("Size requirements must be monotone and require a strict majority")
    return sum(
        (
            Fraction(size * (tail[k] - tail[k + 1]), r * (1 << n))
            for k, r in enumerate(required)
            if r <= size
        ),
        Fraction(),
    )


def fill(size, required, tail):
    """Use spare budget at the strongest observations first. Preserve prior entries."""
    out = list(required)
    n = len(out) - 1
    spare = ALPHA - cost(size, out, tail)
    if spare < 0:
        raise ValueError("No feasible starting allocation")
    lower = 1
    for k in range(n, n // 2, -1):
        mass = Fraction(size * (tail[k] - tail[k + 1]), 1 << n)
        if out[k] <= size:
            spare += mass / out[k]
        least = 1 if not mass else ceil(mass / spare) if spare else size + 1
        lower = min(size + 1, max(lower, least))
        if lower > out[k]:
            raise ArithmeticError("Fill cannot demote an offer")
        out[k] = lower
        if lower <= size:
            spare -= mass / lower
    return tuple(out)


def spread(size, tail):
    """Increase a common multiplier, changing only thresholds it actually affects."""
    n = len(tail) - 2
    rows = range(n // 2 + 1, n + 1)
    need = [size + 1] * (n + 1)
    for k in rows:
        need[k] = min(size + 1, ceil(Fraction(size * tail[k], 1 << n) / ALPHA))
    budget = ALPHA - cost(size, need, tail)
    # Equal rational breakpoints change together. Only integer ratios
    # enter the loop, including the jump from size to inadmissibility.
    while budget < 0:
        active = [k for k in rows if need[k] <= size]
        if not active:
            raise ArithmeticError("No attainable allocation")
        a = min(active, key=lambda k: Fraction(need[k], tail[k]))
        tied = [k for k in active if need[k] * tail[a] == need[a] * tail[k]]
        for k in tied:
            mass = Fraction(size * (tail[k] - tail[k + 1]), 1 << n)
            budget += mass / need[k]
            need[k] += 1
            if need[k] <= size:
                budget -= mass / need[k]
    return tuple(need)


@lru_cache(maxsize=512, typed=True)
def table(size, n, model, levels=1, method="filled"):
    """Minimum batch return count at each vote count from 0 through n."""
    positive(size)
    if method not in METHODS:
        raise ValueError("Unrecognized batch method")
    tail = envelope(n, model, levels)
    if method in ("point", "bonferroni", "harmonic"):
        out = [size + 1] * (n + 1)
        for k in range(n // 2 + 1, n + 1):
            p = Fraction(tail[k], 1 << n)
            if method == "point":
                out[k] = 1 if p <= ALPHA else size + 1
            elif method == "bonferroni":
                out[k] = 1 if size * p <= ALPHA else size + 1
            else:
                out[k] = min(size + 1, ceil(size * harmonic(size) * p / ALPHA))
        out = tuple(out)
    elif method == "strongest":
        out = fill(size, [size + 1] * (n + 1), tail)
    elif method == "spread":
        out = spread(size, tail)
    else:
        out = fill(size, table(size, n, model, levels, "spread"), tail)
    bound = cost(size, out, tail)
    if method in CONTROLLED and bound > ALPHA:
        raise ArithmeticError("Batch limit exceeded")
    return out


def accepted(required):
    """Largest step-up count, retaining missed or rejected trials in the roster."""
    m = positive(len(required))
    if any(type(k) is not int or not 1 <= k <= m + 1 for k in required):
        raise ValueError("Invalid required size")
    return max((i for i, k in enumerate(sorted(required), 1) if k <= i), default=0)


def select(frontiers, *, model, levels, method="filled"):
    """Return the largest covered endpoint index per item, with -1 for silence.

    Each array of length n is nonincreasing. The kth entry gives the last
    level with at least k votes; -1 denotes none. Store a silent case as
    an empty array. Never omit rows after inspecting the other entries.
    """
    m = positive(len(frontiers))
    positive(levels)
    if model not in ("iid", "serial") or method not in METHODS:
        raise ValueError("Unknown model or method")
    needs = []
    for row in frontiers:
        if any(type(v) is not int or not -1 <= v < levels for v in row) or any(
            a < b for a, b in itertools.pairwise(row)
        ):
            raise ValueError("Expected ordered integral evidence for nested questions")
        k = sum(v >= 0 for v in row)
        needs.append(table(m, len(row), model, levels, method)[k] if k else m + 1)
    r = accepted(needs)
    out = []
    for needed, row in zip(needs, frontiers, strict=True):
        if r < needed:
            out.append(-1)
            continue
        rules = table(m, len(row), model, levels, method)
        out.append(max(v for j, v in enumerate(row, 1) if rules[j] <= r))
    if sum(x >= 0 for x in out) != r:
        raise ArithmeticError("Inconsistent batch count")
    return out
