from fractions import Fraction
from itertools import combinations, product
from math import comb

import pytest

from kernsight import remaining as rem
from kernsight.deadlines import Rule, within


def frequency(levels, N, n, k):
    """Literal draw enumeration, with levels given as tuples of vote bitmaps."""
    errors = 0
    for choice in combinations(range(N), n):
        sample = sum(1 << i for i in choice)
        errors += any(
            min((x & sample).bit_count() for x in columns) >= k
            and min((x & ~sample).bit_count() for x in columns) <= (N - n) // 2
            for columns in levels
        )
    return Fraction(errors, comb(N, n))


def test_all_monotone_two_by_two_tables():
    N = 4
    chains = [(a, b) for a in range(1 << N) for b in range(1 << N) if within(b, a)]
    for n in range(1, N):
        for k in range(1, n + 1):
            worst = max(
                frequency(((a, b), (c, d)), N, n, k) for (a, c), (b, d) in combinations(chains, 2)
            )
            for method in rem.METHODS:
                assert worst <= rem.bound(n, N - n, 2, k, method=method).error


def test_three_columns_and_three_nontrivial_levels():
    N = 3
    chains = [
        (a, b, c) for a, b, c in product(range(1 << N), repeat=3) if within(c, b) and within(b, a)
    ]
    for n in range(1, N):
        for k in range(1, n + 1):
            danger = rem.bound(n, N - n, 3, k).error
            for columns in combinations(chains, 3):
                assert frequency(list(zip(*columns, strict=True)), N, n, k) <= danger


def test_exact_scalar_bound_and_size():
    for n, m in product(range(1, 6), repeat=2):
        N = n + m
        for k in range(1, n + 1):
            worst = max(frequency([(2**v - 1,)], N, n, k) for v in range(N + 1))
            assert worst == rem.bound(n, m, 1, k).error
    assert rem.bound(13, 200, 1, 10).error > Fraction(1, 20)
    assert rem.design(13, 200, 10**120).k == 11
    assert rem.design(26, 200, 1).k == 18
    assert rem.design(16, 20, 5).k == 14
    assert rem.design(16, 20, 5, method="union").k == 15
    assert rem.design(16, 20, 5, method="independent_of_width").k == 15
    assert not rem.design(1, 1, 1).possible


def test_anchor_then_complete_cannot_use_single_witness():
    ones = (1 << 27) - 1
    left = ones ^ 3
    right = ones ^ (15 << 2)
    error = frequency([(left, ones), (left, right)], 27, 24, 22)
    assert rem.bound(24, 3, 1, 22).error == Fraction(142, 2925) < rem.ALPHA
    assert rem.ALPHA < error == Fraction(167, 2925) <= rem.bound(24, 3, 2, 22).error


def test_obligations_match_explicit_boundaries():
    assert rem.obligations(Rule(83, 16)) == 1
    assert rem.obligations(Rule(160, 3, ((2**80 - 1, 1), ((2**80 - 1) << 80, 2)))) == (
        3 + 2 * 80**2
    )
    for num in range(7):
        for covers in combinations(range(15), num):
            if any(within(a, b) for a, b in combinations(covers, 2)):
                continue
            rest = {j for j in range(16) if not any(within(j, a) for a in covers)}
            boundary = [j for j in rest if not any(within(i, j) for i in rest - {j})]
            rule = Rule(4, 3, tuple((d, 1) for d in covers))
            assert rem.obligations(rule) == 1 + num + 2 * len(boundary)


def test_monotone_cutoff_search():
    for method, n, m, b in product(rem.METHODS, range(1, 18), (1, 2, 7, 64, 200), (1, 5, 19)):
        costs = [rem.bound(n, m, b, k, method=method).error for k in range(1, n + 2)]
        assert sorted(costs, reverse=True) == costs
        assert rem.design(n, m, b, method=method).k == next(
            i for i, x in enumerate(costs, 1) if x <= rem.ALPHA
        )


def test_malformed_designs_rejected():
    for args in [(True, 16, 1), (1, 0, 5), (1, 7, -1), (1, 2, 7.5)]:
        with pytest.raises(ValueError):
            rem.design(*args)
    with pytest.raises(ValueError):
        rem.bound(13, 200, 1, 15)
    with pytest.raises(ValueError):
        rem.design(13, 200, 3, method="estimate")
