"""Exhaustive small examples with no polynomial or band calculations."""

from collections import Counter
from fractions import Fraction
from itertools import product

import pytest

from kernsight import assignment as paired


def tables(realized, alt):
    for flips in product((False, True), repeat=len(alt)):
        yield sum(y if f else x for x, y, f in zip(realized, alt, flips, strict=True))


def invert(realized, risks):
    sums = {r: [] for r in risks}
    s = sum(realized)
    for alt in product((-1, 0, 1), repeat=len(realized)):
        total = s + sum(alt)
        extreme = sum(abs(2 * t - total) >= abs(2 * s - total) for t in tables(realized, alt))
        for risk in risks:
            if Fraction(extreme, 2 ** len(realized)) > risk:
                sums[risk].append(total)
    return {k: (min(v), max(v)) for k, v in sums.items()}


def materialize(w, l, z, plan):
    alt = []
    for n, x, f, g, a, b in (
        (w, 1, plan.win_to_loss, plan.win_to_tie, -1, 0),
        (l, -1, plan.loss_to_win, plan.loss_to_tie, 1, 0),
        (z, 0, plan.tie_to_loss, plan.tie_to_win, -1, 1),
    ):
        assert min(f, g, n - f - g) >= 0
        alt.extend([a] * f + [b] * g + [x] * (n - f - g))
    return tuple(alt)


@pytest.mark.parametrize("size", [1, 2, 3, 4, 5])
def test_projection_matches_every_completion_and_every_order(size):
    risks = (Fraction(1, 100), Fraction(1, 20), Fraction(1, 8), Fraction(1, 2), Fraction(3, 4))
    for w in range(size + 1):
        for l in range(size - w + 1):
            z = size - w - l
            actual = (1,) * w + (-1,) * l + (0,) * z
            expected = invert(actual, risks)
            bands = paired.intervals(w, l, z, risks=risks, inactive=7)
            for risk in risks:
                interval = bands[risk]
                assert (interval.lower, interval.upper) == expected[risk]
                assert interval.denominator == 2 * (size + 7)
                for plan, point in (
                    (interval.minimum, interval.lower),
                    (interval.maximum, interval.upper),
                ):
                    alt = materialize(w, l, z, plan)
                    assert point == sum(actual) + sum(alt)
                    assert point == 2 * sum(actual) - plan.residual()
                    tail = sum(
                        abs(2 * t - point) >= abs(plan.residual()) for t in tables(actual, alt)
                    )
                    assert Fraction(tail, 2**size) > risk


def test_two_sided_coverage_under_every_small_potential_table():
    n = 4
    risks = (Fraction(1, 8), Fraction(1, 4), Fraction(1, 2))
    lookup = {}
    for observed in product((-1, 0, 1), repeat=n):
        w, l = observed.count(1), observed.count(-1)
        lookup[observed] = paired.intervals(w, l, n - w - l, risks=risks)
    for a, b in product(lookup, repeat=2):
        population = sum(a) + sum(b)
        misses = Counter()
        for realized in product(*zip(a, b, strict=True)):
            for risk, limits in lookup[realized].items():
                misses[risk] += int(not limits.lower <= population <= limits.upper)
        assert all(Fraction(misses[r], 2**n) <= r for r in risks)


def test_zero_horizon_and_bad_arguments():
    result = paired.intervals(0, 0, 0, inactive=4)[Fraction(1, 20)]
    assert (result.lower, result.upper, result.denominator) == (0, 0, 8)
    for args in ((0, 0, 0), (1, -1, 1), (True, 0, 2), (0.5, 1, 1)):
        with pytest.raises(ValueError):
            paired.intervals(*args)
    for problem in ([], [Fraction(-1)], [Fraction(1)], [0.05]):
        with pytest.raises(ValueError):
            paired.intervals(3, 2, 1, risks=problem)


@pytest.mark.parametrize("w,l,z", [(6, 0, 0), (0, 0, 6), (4, 1, 1), (2, 0, 6)])
def test_primary_thresholds_enough_assignments_for_tail_rejection(w, l, z):
    risks = (Fraction(1, 100), Fraction(1, 20))
    # Cache brute force over sign vectors by sorted absolute jumps.
    observed = (1,) * w + (-1,) * l + (0,) * z
    s = sum(observed)
    possibilities = {r: [] for r in risks}
    masses = {}
    for alt in product((-1, 0, 1), repeat=len(observed)):
        jumps = tuple(sorted(abs(x - y) for x, y in zip(observed, alt, strict=True)))
        if jumps not in masses:
            masses[jumps] = Counter(
                abs(sum(v)) for v in product(*[(-jump, jump) for jump in jumps])
            )
        extreme = sum(count for x, count in masses[jumps].items() if x >= abs(s - sum(alt)))
        for risk in risks:
            if Fraction(extreme, 2 ** len(observed)) > risk:
                possibilities[risk].append(s + sum(alt))
    intervals = paired.intervals(w, l, z, risks=risks)
    for risk in risks:
        assert (intervals[risk].lower, intervals[risk].upper) == (
            min(possibilities[risk]),
            max(possibilities[risk]),
        )


def test_reversal_nesting_and_parity():
    primary = Fraction(1, 20)
    family = Fraction(1, 100)
    data = paired.intervals(18, 0, 47, inactive=55, risks=(primary, family))
    reverse = paired.intervals(0, 18, 47, inactive=55, risks=(primary, family))
    assert (data[primary].lower, data[primary].upper) == (14, 56)
    assert data[family].lower <= data[primary].lower <= data[primary].upper <= data[family].upper
    for risk in (primary, family):
        assert data[risk].lower == -reverse[risk].upper
        assert data[risk].upper == -reverse[risk].lower
