"""Short-horizon first alarms from growing reference ranks and local high readings.

Monitor positive raw times. A supplied high flag can constrain a signal,
never create a rank pattern. The reference for a suffix ends immediately
before that suffix. All channels are checked at every permitted observation.
"""

from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
from math import comb, isfinite

WARM = 16
HORIZON = 24
LIMIT = Fraction(1, 20)
A = (3, 0)
B = (4, 1)
SIGNALS = ("two", "three", "fixed", "strict", "trim", "rank_only", "rank")


def single_bound(run, *, warm=WARM, horizon=HORIZON):
    """Sum the probabilities for all suffixes with w values in the largest w+s."""
    w, s = run
    if not 0 <= s < warm or w < 1 or horizon < 1:
        raise ValueError("Invalid order statistic, warm count or horizon")
    return sum(
        (Fraction(comb(w + s, w), comb(t + w, w)) for t in range(warm, warm + horizon - w + 1)),
        start=Fraction(0),
    )


def union_bound(*, warm=WARM, horizon=HORIZON):
    # Given B, an A on its first/last three has probability 1/4 and 1/10.
    # Both have probability 1/20. Charge B only outside those two events.
    return single_bound(A, warm=warm, horizon=horizon) + Fraction(7, 10) * single_bound(
        B, warm=warm, horizon=horizon
    )


@lru_cache(maxsize=128)
def design(channels):
    """The rule is set from channel count alone, before observing the warm rows."""
    if type(channels) is not int or channels < 1:
        raise ValueError("Include at least one channel")
    for windows, bound in (
        ((A, B), union_bound()),
        ((A,), single_bound(A)),
        ((B,), single_bound(B)),
    ):
        if channels * bound <= LIMIT:
            return windows, channels * bound
    for w in range(4, HORIZON + 1):
        b = channels * single_bound((w, 0))
        if b <= LIMIT:
            return ((w, 0),), b
    raise ValueError("Too many channels for a nonempty monitoring window")


def _valid(row, width):
    if len(row) != width or any(isinstance(x, bool) or not isfinite(x) or x <= 0 for x in row):
        raise ValueError("Provide one finite positive duration per channel")


class Monitor:
    """Maintain the two largest earlier times and recent observations per channel."""

    def __init__(self, reference):
        rows = tuple(tuple(row) for row in reference)
        if len(rows) != WARM:
            raise ValueError("Exactly 16 reference rows required")
        self.width = len(rows[0])
        self.windows, self.bound = design(self.width)
        for row in rows:
            _valid(row, self.width)
        self.largest = [tuple(sorted(xs, reverse=True)[:2] for xs in zip(*rows, strict=True))]
        self.times = []
        self.high = []

    def _above(self, i, run, *, fixed=False):
        n, s = run
        if len(self.times) < n:
            return False
        threshold = self.largest[0 if fixed else -n][i][s]
        return all(row[i] > threshold for row in self.times[-n:])

    def add(self, values, high):
        """Return methods meeting their condition at this row, without reading a later row."""
        if len(self.times) >= HORIZON:
            raise ValueError("Rank design exhausted its 24 post-warm observations")
        row, flags = tuple(values), tuple(high)
        _valid(row, self.width)
        if len(flags) != self.width or any(type(h) is not bool for h in flags):
            raise ValueError("One Boolean size flag per channel required")
        self.times.append(row)
        self.high.append(flags)
        fired = set()
        for i, value in enumerate(row):
            rank = any(self._above(i, w) for w in self.windows)
            if rank:
                fired.add("rank_only")
            if len(self.high) < 2 or not flags[i] or not self.high[-2][i]:
                continue
            fired.add("two")
            if len(self.high) >= 3 and self.high[-3][i]:
                fired.add("three")
            if self._above(i, A):
                fired.add("strict")
            if self._above(i, B):
                fired.add("trim")
            if self._above(i, (4, 0), fixed=True):
                fired.add("fixed")
            if rank:
                fired.add("rank")
        self.largest.append(
            tuple(
                sorted((*pair, v), reverse=True)[:2]
                for pair, v in zip(self.largest[-1], row, strict=True)
            )
        )
        return frozenset(fired)
