"""Exact sensitivity to a short uniform sample of recorded, matched rows.

A column names one necessary condition. Its bits mark rows that do
not contribute the required vote. A separate veto forbids selection
of rows where a recommended output is wrong. The population is fixed.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from math import comb
from typing import NamedTuple


class Ways(NamedTuple):
    passing: int
    total: int

    @property
    def probability(self):
        return Fraction(self.passing, self.total)


def _parameters(size, n, k, replace):
    if (
        type(replace) is not bool
        or any(type(i) is not int for i in (size, n, k))
        or size <= 0
        or not 1 <= k <= n
        or (not replace and n > size)
    ):
        raise ValueError("Invalid sample size or vote threshold")


def timing_bound(size, n, k, *, replace=False):
    """Upper tail for one timing condition with at most floor(size / 2) votes."""
    _parameters(size, n, k, replace)
    good = size // 2
    if replace:
        return Fraction(
            sum(comb(n, j) * good**j * (size - good) ** (n - j) for j in range(k, n + 1)),
            size**n,
        )
    return Fraction(
        sum(comb(good, j) * comb(size - good, n - j) for j in range(k, n + 1)),
        comb(size, n),
    )


def _maximal(masks):
    """A subset of an already bounded failure column is bounded for free."""
    result = []
    for m in sorted(set(masks), key=lambda x: (-x.bit_count(), x)):
        if m and not any(m & x == m for x in result):
            result.append(m)
    return tuple(result)


def _groups(available, columns):
    groups = Counter()
    while available:
        flag = available & -available
        groups[tuple(j for j, col in enumerate(columns) if flag & col)] += 1
        available ^= flag
    return groups


def _count(groups, budgets, n, replace):
    """Enumerate multiplicities of incidence patterns and sum integer weights."""
    # Choose the rows missing no conditions last. They fill the remaining positions.
    width = len(budgets)
    perfect = groups.get((), 0)
    if not width:
        return perfect**n if replace else comb(perfect, n)
    stages = sorted((tag for tag in groups if tag), key=lambda tag: (-len(tag), tag))
    last = {j: i for i, tag in enumerate(stages) for j in tag}
    states = {(0, (0,) * width): 1}
    remaining = sum(groups.values())
    for i, tag in enumerate(stages):
        m = groups[tag]
        remaining -= m
        choices = [m**j if replace else comb(m, j) for j in range(min(budgets[j] for j in tag) + 1)]
        end = tuple(j for j in tag if last[j] == i)
        updated = defaultdict(int)
        for (used, misses), weight in states.items():
            least = 0 if replace else max(0, n - used - remaining)
            most = min(n - used, min(budgets[j] - misses[j] for j in tag))
            if not replace:
                most = min(most, m)
            for count in range(least, most + 1):
                values = list(misses)
                for j in tag:
                    values[j] += count
                # No future row in the schedule can change a retired constraint.
                for j in end:
                    values[j] = 0
                factor = choices[count]
                if replace:
                    factor *= comb(used + count, count)
                updated[used + count, tuple(values)] += weight * factor
        states = updated
    return sum(
        weight * (comb(n, used) * perfect ** (n - used) if replace else comb(perfect, n - used))
        for (used, _), weight in states.items()
    )


@dataclass(frozen=True)
class Ballots:
    """Fixed, uniquely identified observations for one frozen claim."""

    tokens: tuple[int, ...]
    against: tuple[int, ...]
    veto: int = 0
    eligible: bool = True

    def __post_init__(self):
        if (
            type(self.tokens) is not tuple
            or not self.tokens
            or type(self.against) is not tuple
            or not self.against
            or len(set(self.tokens)) != len(self.tokens)
            or any(type(x) is not int for x in self.tokens)
            or type(self.eligible) is not bool
            or any(
                type(m) is not int or m < 0 or m.bit_length() > self.size
                for m in (*self.against, self.veto)
            )
        ):
            raise ValueError("Require complete vote columns, unique row IDs and a fixed gate")

    @property
    def size(self):
        return len(self.tokens)

    @property
    def minimum(self):
        return self.size - max(c.bit_count() for c in self.against)

    @property
    def majority(self):
        return self.minimum * 2 > self.size

    @property
    def supported(self):
        return self.eligible and not self.veto and self.majority

    def both(self, other: Ballots) -> Ballots:
        if self.tokens != other.tokens:
            raise ValueError("Pair claims on identical input identifiers in the same order")
        return Ballots(
            self.tokens,
            self.against + other.against,
            self.veto | other.veto,
            self.eligible and other.eligible,
        )

    def ways(self, n: int, k: int, *, replace=False) -> Ways:
        """Count subsets or ordered iid draws, always using the full denominator."""
        _parameters(self.size, n, k, replace)
        total = self.size**n if replace else comb(self.size, n)
        allowed = ((1 << self.size) - 1) ^ self.veto
        if not self.eligible or not allowed:
            return Ways(0, total)
        available = allowed.bit_count()
        masks = [x & allowed for x in self.against]
        need = 1 if replace else k
        if any(available - m.bit_count() < need for m in masks):
            return Ways(0, total)
        columns = _maximal(m for m in masks if replace or m.bit_count() > n - k)
        value = _count(_groups(allowed, columns), (n - k,) * len(columns), n, replace)
        if not 0 <= value <= total:
            raise ArithmeticError("Invalid multiplicity")
        return Ways(value, total)


class Split(NamedTuple):
    both: int
    first_only: int
    second_only: int
    neither: int

    @property
    def total(self):
        return sum(self)


def _joint(population, n, k, held_k):
    """Count n-subsets passing on both the subset and its complement."""
    if population.veto or not population.eligible:
        return 0
    if population.minimum < k + held_k:
        return 0
    full = (1 << population.size) - 1
    needed = {}
    for f in _maximal(population.against):
        # At most n-k misses in the short set and enough votes left
        # in the complement, i.e. an upper bound on short successes.
        success = full ^ f
        for mask, bound in ((f, n - k), (success, success.bit_count() - held_k)):
            if bound < min(n, mask.bit_count()):
                needed[mask] = min(bound, needed.get(mask, n))
    columns = tuple(needed)
    return _count(_groups(full, columns), tuple(needed.values()), n, False)


def partitions(population: Ballots, n: int, k: int, held_k: int) -> Split:
    """Fixed vote columns, uniform n-subset first, remaining rows second."""
    _parameters(population.size, n, k, False)
    _parameters(population.size, population.size - n, held_k, False)
    short = population.ways(n, k)
    long = population.ways(population.size - n, held_k)
    joint = _joint(population, n, k, held_k)
    split = Split(
        joint,
        short.passing - joint,
        long.passing - joint,
        short.total - short.passing - long.passing + joint,
    )
    if min(split) < 0 or split.total != short.total or short.total != long.total:
        raise ArithmeticError("Inconsistent split marginals")
    return split
