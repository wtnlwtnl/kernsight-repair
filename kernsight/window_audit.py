"""Randomization inference for a fixed list of future matched outcomes.

The table may be arbitrarily ordered and dependent. The indices sampled for
confirmation must be uniform without replacement and independent of the list.
"""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from math import comb

from . import ranges


def validate(size, n):
    if type(n) is not int or type(size) is not int or not 1 <= n <= size:
        raise ValueError("Positive sample no larger than the finite window required")


@lru_cache(maxsize=256)
def threshold(size, n):
    """Uniform sampling without replacement, strict majority in a fixed list."""
    validate(size, n)
    half, numer, total = size // 2, 0, comb(size, n)
    for k in range(n, -1, -1):
        numer += comb(half, k) * comb(size - half, n - k)
        if numer * 20 > total:
            return k + 1
    raise AssertionError


def plan(size, n, rng: random.Random | None = None):
    """Draw positions before access to the confirmation rows. Return 1-based positions."""
    validate(size, n)
    generator = rng if rng is not None else random.SystemRandom()
    return tuple(sorted(generator.sample(range(1, size + 1), n)))


@dataclass(frozen=True)
class Window:
    scores: tuple[tuple[int, ...], ...]
    veto: tuple[bool, ...]

    def __post_init__(self):
        if (
            not self.scores
            or not self.scores[0]
            or len(self.veto) != self.size
            or any(len(row) != len(self.scores[0]) for row in self.scores)
            or any(
                type(z) is not int or not -1 <= z <= ranges.LAST for row in self.scores for z in row
            )
            or any(
                type(b) is not bool or (b and row[0] >= 0)
                for row, b in zip(self.scores, self.veto, strict=True)
            )
        ):
            raise ValueError("Invalid window of ordinal votes")

    @property
    def size(self):
        return len(self.scores)

    @property
    def truth(self):
        # Every required vote has a strict population majority. A sampled veto is separate.
        return ranges.level(self.scores, self.size // 2 + 1)

    def __add__(self, other):
        return Window(self.scores + other.scores, self.veto + other.veto)

    def prefix(self, n):
        validate(self.size, n)
        k = ranges.threshold(n)
        return -1 if any(self.veto[:n]) else ranges.level(self.scores[:n], k)

    def histogram(self, level):
        if type(level) is not int or not 0 <= level <= ranges.LAST + 1:
            raise ValueError("Level is outside the supported sequence")
        masks = Counter(
            sum(1 << j for j, x in enumerate(row) if x < level)
            for row, b in zip(self.scores, self.veto, strict=True)
            if not b
        )
        return tuple(sorted(masks.items()))

    def count(self, n, k, level):
        """Number of size-n samples whose score is at least level and have no veto."""
        validate(self.size, n)
        if type(k) is not int or not 1 <= k <= n + 1:
            raise ValueError("Expected a possible vote threshold or n+1")
        return _solutions(n, k, len(self.scores[0]), self.histogram(level))


@lru_cache(maxsize=8192)
def _solutions(n, k, m, hist):
    """Group failures in the same columns, choose distinct rows, fill with perfect matches."""
    if k > n or sum(count for _, count in hist) < n:
        return 0
    allowed = n - k
    zero = dict(hist).get(0, 0)
    if zero + m * allowed < n:
        return 0
    states = {(0,) * (m + 1): 1}
    for mask, count in hist:
        if mask == 0:
            continue
        affected = tuple(j + 1 for j in range(m) if mask & (1 << j))
        nxt = Counter(states)
        for state, ways in states.items():
            bound = min(count, n - state[0], *(allowed - state[j] for j in affected))
            for take in range(1, bound + 1):
                after = list(state)
                after[0] += take
                for j in affected:
                    after[j] += take
                nxt[tuple(after)] += ways * comb(count, take)
        states = nxt
    return sum(ways * comb(zero, n - state[0]) for state, ways in states.items())


def evaluate(window, n, *, allow=True):
    """Conditional on one fixed nomination. The prefix is a deterministic comparator."""
    size, truth = window.size, window.truth
    validate(size, n)
    denom = comb(size, n)
    first = window.prefix(n) if allow else -1
    result = {
        "size": size,
        "truth": truth,
        "n": n,
        "veto_rows": sum(window.veto),
        "panel_veto": not allow,
        "samples": denom,
        "prefix": first,
        "error": first > truth,
    }
    for policy, k in [("sample", ranges.threshold(n)), ("finite", threshold(size, n))]:
        claims = {
            key: window.count(n, k, lev) if allow else 0
            for key, lev in (("anchor", 0), ("box", 501), ("error", truth + 1))
        }
        if not 0 <= max(claims["box"], claims["error"]) <= claims["anchor"] <= denom:
            raise ValueError("Events are not nested")
        if policy == "finite" and 20 * claims["error"] > denom:
            raise ValueError("Hypergeometric bound violated")
        result[policy] = {"k": k, **claims}
    return result
