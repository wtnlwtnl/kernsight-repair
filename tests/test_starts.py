"""Verify the chunk recursion by exact tiny cases and forward conditioning."""

from fractions import Fraction as F
from itertools import product
from math import comb

import pytest

from kernsight import deadlines, minimal, pilot
from kernsight import starts as s


def test_endpoints_saturate_null():
    for size in range(1, 12):
        seen = set()
        for i, j, p in s.support(size):
            assert 0 <= p <= 1 and i <= j
            assert i * p + j * (1 - p) == F(size, 2)
            assert (i, j) not in seen
            seen.add((i, j))
        assert seen == {
            (i, j)
            for i in range(size + 1)
            for j in range(size + 1)
            if 2 * i < size < 2 * j or 2 * i == size == 2 * j
        }


@pytest.mark.parametrize("n", (13, 16, 26))
def test_fresh_start_each_measurement(n):
    curve, _ = s.certificate((1,) * n)
    for k, x in enumerate(curve):
        assert x == F(sum(comb(n, i) for i in range(k, n + 1)), 2**n)


def test_all_hit_counterexample():
    for pieces in [(2, 3, 4), (3, 1, 1), (8, 8, 8, 2), (1, 1, 1, 1, 1)]:
        curve, _ = s.certificate(pieces)
        assert curve[-1] == F(1, 2 ** len(pieces))
        assert (s.critical(pieces) is None) == (len(pieces) < 5)


def test_bruteforce_adaptive_second_pair():
    from collections import Counter

    law = [(F(1, 2), 0, F(1, 2)), (0, 1, 0)]
    max_upper = [0] * 5
    for first, *next_three in product(law, repeat=4):
        score = Counter()
        for i, p in enumerate(first):
            for j, q in enumerate(next_three[i]):
                score[i + j] += p * q
        for k in range(5):
            max_upper[k] = max(max_upper[k], sum(x for j, x in score.items() if j >= k))
    assert s.certificate((2, 2))[0] == tuple(max_upper)


def test_counts_match_all_ordered_combinations():
    roster = ((0, 1, 0, 0), (1, 1, 0, 1))
    for sizes in [(1, 1, 1), (2, 1), (3, 3), (4,)]:
        slow = [0] * (1 + sum(sizes))
        for starts in product(range(8), repeat=len(sizes)):
            y = sum(
                roster[offset // 4][(offset + d) % 4]
                for offset, size in zip(starts, sizes, strict=True)
                for d in range(size)
            )
            slow[y] += 1
        actual = s.distribution(s.histogram(roster, size) for size in sizes)
        assert tuple(slow) == actual


def test_unavailable_and_adapted_plans():
    target = minimal.Target((100, 100, 100), (0, 1))
    rows = [
        pilot.Block(
            i,
            tuple(range(7)),
            {k: (1, 1, 1) if k == 1 else (200, 200, 200) for k in range(7)},
            dict.fromkeys(range(7), True),
        )
        for i in range(3)
    ]
    p = deadlines.plan(rows, target, (0, 1, 2))
    assert s.adapted(p, 1) == p
    assert s.adapted(p, 2).design.k == 21
    assert s.adapted(p, 3).design.k == 22
    assert s.adapted(p, 4).design.k == 23
    assert s.adapted(p, 5).design.k == 24
    assert s.adapted(p, 6).design.k == 26
    assert s.adapted(p, 7) is None


def test_malformed_designs():
    for sizes in [(), (0,), (-2,), (True,), [1]]:
        with pytest.raises(ValueError):
            s.certificate(sizes)
    for n, b in [(5, 8), (0, 0), (2, 0), (1, 1.0)]:
        with pytest.raises(ValueError):
            s.chunks(n, b)
    for bad in ((), ((1, 0), (0,)), ((1, 3),)):
        with pytest.raises(ValueError):
            s.histogram(bad, 1)
    with pytest.raises(ValueError):
        s.distribution([(1, 2), (0, -1)])
