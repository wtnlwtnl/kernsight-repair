"""Finite-sampling calculations checked against every possible small draw."""

from __future__ import annotations

from fractions import Fraction
from itertools import combinations, product
from math import comb
from random import Random

import pytest

from kernsight.redraw import Ballots, Ways, timing_bound


def brute(table, n, k, replace):
    def agrees(ids):
        return (
            table.eligible
            and not any((table.veto >> i) & 1 for i in ids)
            and all(sum(((mask >> i) & 1) == 0 for i in ids) >= k for mask in table.against)
        )

    source = range(table.size)
    draws = product(source, repeat=n) if replace else combinations(source, n)
    values = [agrees(d) for d in draws]
    return Ways(sum(values), len(values))


@pytest.mark.parametrize("replace", [True, False])
def test_all_two_column_panels(replace):
    for x, y, veto in product(range(8), repeat=3):
        p = Ballots((4, 8, 1), (x, y), veto)
        for n in range(1, 4):
            for k in range(1, n + 1):
                answer = p.ways(n, k, replace=replace)
                assert answer == brute(p, n, k, replace)
                if not p.majority:
                    assert answer.probability <= timing_bound(3, n, k, replace=replace)
        assert p.supported == bool(brute(p, 3, 2, False).passing)


@pytest.mark.parametrize("replace", [True, False])
def test_wider_random_panels(replace):
    rng = Random(202611)
    for _ in range(130):
        n = rng.randint(1, 4)
        k = rng.randint(1, n)
        v = 1 << rng.randrange(6) if rng.randrange(2) else 0
        tags = tuple(rng.getrandbits(6) for _ in range(8))
        p = Ballots(tuple(range(6)), tags, v)
        assert p.ways(n, k, replace=replace) == brute(p, n, k, replace)
        if not p.majority:
            assert p.ways(n, k, replace=replace).probability <= timing_bound(
                6, n, k, replace=replace
            )


def test_joint_paired_and_disjoint():
    a = Ballots((4, 2, 6, 8), (3,))
    b = Ballots(a.tokens, (12,))
    assert a.ways(2, 2) == b.ways(2, 2) == Ways(1, 6)
    assert a.both(b).ways(2, 2).passing == 0
    assert a.both(a).ways(2, 2).passing == 1
    assert a.both(b).ways(2, 1) == Ways(4, 6)
    with pytest.raises(ValueError):
        a.both(Ballots(tuple(reversed(b.tokens)), (12,)))


def test_unseen_veto_and_edge():
    a = Ballots(tuple(range(200)), (1,), 1)
    assert a.majority and not a.supported
    assert a.ways(13, 10).probability == Fraction(187, 200)
    assert a.ways(13, 10, replace=True).probability == Fraction(199, 200) ** 13
    stopped = a.both(Ballots(a.tokens, (0,), 0, False))
    assert not stopped.supported
    assert stopped.ways(26, 18) == Ways(0, comb(200, 26))


def test_critical_values():
    for size in (64, 200):
        p = Ballots(tuple(range(size)), ((1 << (size // 2)) - 1,))
        for n, k in ((13, 10), (26, 18)):
            for replace in (True, False):
                bound = timing_bound(size, n, k, replace=replace)
                assert bound == p.ways(n, k, replace=replace).probability
                assert bound < Fraction(1, 20)
        assert timing_bound(size, 13, 10, replace=True) == Fraction(378, 8192)


def test_invalid_samples():
    for args in [
        ((), (0,)),
        ((1, 2), ()),
        ((1,), (-1,)),
        ((1,), (2,)),
        ((1, 1), (0,)),
        ((1,), (0,), True),
        ((1,), (0,), 0, 1),
    ]:
        with pytest.raises(ValueError):
            Ballots(*args)
    b = Ballots((1,), (0,))
    for args in [(2, 1), (1, 2), (0, 0), (1, 0), (1, True)]:
        with pytest.raises(ValueError):
            b.ways(*args)
