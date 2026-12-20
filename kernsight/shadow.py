"""Serial old/live pairs. Bound one early alarm OR a false conditional repair claim.

The pre-change votes must be conditionally subfair. Random order needs
invariance of the two time slots to the current assignment under the null.
The repair bound still requires fresh conditionally i.i.d. confirmation
rows. See docs/shadow.md for the precise event and limits.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from itertools import pairwise
from math import comb
from statistics import median

from .grades import Design

HORIZON = 24
WARM = 16
ALPHA = Fraction(1, 20)
NULL = Fraction(1, 2)
ALT = Fraction(4, 5)
RUN = 8
BET_STARTS = HORIZON - RUN + 1
SWITCH = 16
METHODS = ("coupled", "uniform", "prefix", "constant", "loose", "split", "bet", "fast")


def _integer(n, lo, hi):
    return type(n) is int and lo <= n <= hi


@lru_cache(maxsize=64, typed=True)
def survivors(d, horizon=HORIZON):
    """Unconditional fair-bit probabilities of survival by unfinished run length."""
    if not _integer(horizon, 1, 256) or not _integer(d, 1, horizon):
        raise ValueError("Invalid run or time horizon")
    rows = [(Fraction(1),) + (Fraction(0),) * (d - 1)]
    for _ in range(horizon):
        prev = rows[-1]
        rows.append((sum(prev) / 2, *(v / 2 for v in prev[:-1])))
    return tuple(rows)


def crossings(d, horizon=HORIZON):
    return tuple(1 - sum(row) for row in survivors(d, horizon))


def _weights(d, m, survival):
    horizon = len(survival) - 1
    # For a surviving prefix with p trailing ones the earliest later
    # crossing is m+d-p, whose zero-based index in the tail list is m-p.
    return [(m - p, mass) for p, mass in enumerate(survival[m]) if mass and m + d - p <= horizon]


def risk(d, rates, *, horizon=HORIZON):
    """One rate per possible alarm, d through horizon. Return bounds for m=0..H."""
    rows = survivors(d, horizon)
    seq = tuple(rates)
    if (
        len(seq) != horizon - d + 1
        or not all(isinstance(x, Fraction) and 0 <= x <= 1 for x in seq)
        or any(a < b for a, b in pairwise(seq))
    ):
        raise ValueError("Need one nonincreasing rational error rate per possible alarm")
    return tuple(
        1 - sum(row) + sum(seq[i] * u for i, u in _weights(d, m, rows))
        for m, row in enumerate(rows)
    )


@lru_cache(maxsize=1)
def constant_cap():
    """Largest constant tail ceiling allowed for the 8-run detector."""
    rows = survivors(RUN)
    bounds = []
    for m, row in enumerate(rows):
        mass = sum(u for _, u in _weights(RUN, m, rows))
        left = ALPHA - (1 - sum(row))
        if left < 0:
            raise ValueError("Alarm alone violates the required risk")
        if mass:
            bounds.append(left / mass)
    return min(bounds)


@lru_cache(maxsize=64, typed=True)
def frontier(limit):
    """Nondominated single-condition designs under an upper row budget, by size."""
    if not _integer(limit, 5, 64):
        raise ValueError("Need a row limit between 5 and 64")
    options = []
    for n in range(5, limit + 1):
        f = p = 0
        for k in range(n, 0, -1):
            count = comb(n, k)
            f += count
            if 20 * f > 2**n:
                break
            p += count * 4**k
            options.append((Fraction(f, 2**n), -Fraction(p, 5**n), n, k))
    keep = []
    best = (Fraction(0), 0)
    for f, neg, n, k in sorted(options):
        if (neg, n) < best:
            keep.append((f, -neg, Design(n, k)))
            best = (neg, n)
    return tuple(keep)


@lru_cache(maxsize=256, typed=True)
def optimal(nmax, cap):
    if not isinstance(cap, Fraction) or not 0 <= cap <= ALPHA:
        raise ValueError("Need an exact tail cap at most five percent")
    for rate, _, candidate in reversed(frontier(nmax)):
        if rate <= cap:
            return candidate
    raise ValueError("Insufficient row budget for this rate")


def minimum(method):
    if method not in METHODS:
        raise ValueError("Unknown alarm design")
    return {"split": 9, "bet": 1, "fast": 2}.get(method, RUN)


@lru_cache(maxsize=256, typed=True)
def designs(method, t):
    """Choose the one- and two-edit tests before using confirmation outcomes."""
    if not _integer(t, minimum(method), HORIZON):
        raise ValueError("Impossible time for this alarm")
    if method == "coupled":
        cap = ALPHA if t <= SWITCH else constant_cap()
    elif method == "constant":
        cap = constant_cap()
    elif method in ("loose", "fast"):
        cap = ALPHA
    elif method in ("bet", "split"):
        cap = ALPHA / 2
    else:
        f = crossings(RUN)[HORIZON if method == "uniform" else t - 1]
        cap = (ALPHA - f) / (1 - f)
    return (optimal(29, cap), optimal(14, cap))


@lru_cache(maxsize=32)
def rates(method):
    return tuple(
        max(v.tail(NULL) for v in designs(method, t)) for t in range(minimum(method), HORIZON + 1)
    )


def _row(ns, width):
    x = tuple(ns)
    if not x or len(x) != width or any(not _integer(v, 1, 2**52) for v in x) or sum(x) > 2**52:
        raise ValueError("Need one positive integer time per stage with sum at most 2^52")
    return x


@dataclass(frozen=True)
class Reference:
    twice: tuple[int, ...]

    def __post_init__(self):
        if not self.twice or any(not _integer(v, 2, 2**53) for v in self.twice):
            raise ValueError("Invalid doubled stage baseline")

    @classmethod
    def from_times(cls, rows):
        warm = tuple(tuple(r) for r in rows)
        if len(warm) != WARM:
            raise ValueError("Use exactly 16 old readings")
        for row in warm:
            _row(row, len(warm[0]))
        # Compute twice each median exactly, including half-nanosecond medians.
        twice = []
        for col in zip(*warm, strict=True):
            x = sorted(col)
            twice.append(x[7] + x[8])
        return cls(tuple(twice))

    def pressure(self, ns):
        values = _row(ns, len(self.twice))
        return max(
            Fraction(8 * sum(values), 5 * sum(self.twice)),
            *(Fraction(4 * v, 3 * b) for v, b in zip(values, self.twice, strict=True)),
        )

    def vote(self, live, old):
        return self.pressure(live) > max(1, self.pressure(old))

    def rank(self, pairs):
        """Alternative rank after an eight-run alarm, using its matched observations."""
        if len(pairs) != RUN:
            raise ValueError("Need the last eight matched observations")
        rows = []
        for x, y in pairs:
            if not self.vote(x, y):
                raise ValueError("The entire trailing run must qualify")
            # 20 times the requested recovery. The common scale cancels in the rank.
            denom = max(4 * sum(x), 20 * sum(x) - 15 * sum(self.twice))
            rows.append(tuple(Fraction(a - b, denom) for a, b in zip(x, y, strict=True)))
        scores = [median(col) for col in zip(*rows, strict=True)]
        return tuple(sorted(range(len(scores)), key=lambda i: -scores[i]))


class Watch:
    """Expose first alarm times from a common bit stream without using deployment labels."""

    def __init__(self):
        self.run = 0
        self.t = 0
        self.first = dict.fromkeys((2, 8, 9, "bet"))
        self.capital = (Fraction(0), Fraction(0))
        self.wealth = Fraction(1)

    def add(self, vote):
        if type(vote) is not bool or self.t >= HORIZON:
            raise ValueError("Expected one Boolean per monitored input, at most 24")
        self.t += 1
        self.run = self.run + 1 if vote else 0
        for d in (2, 8, 9):
            if self.run >= d and self.first[d] is None:
                self.first[d] = self.t
        # Each time within the first 17 starts two unit accounts. Future
        # accounts still have unit wealth and are included in the mixture.
        new = int(self.t <= BET_STARTS)
        left = max(0, BET_STARTS - self.t)
        a, b = self.capital
        self.capital = (
            (a + new) * (2 * ALT if vote else 2 * (1 - ALT)),
            (b + new) * (2 if vote else 0),
        )
        self.wealth = (sum(self.capital) + 2 * left) / (2 * BET_STARTS)
        if self.first["bet"] is None and self.wealth >= 40:
            self.first["bet"] = self.t
        return dict(self.first)
