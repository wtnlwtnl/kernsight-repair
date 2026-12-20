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


def split_reference(p, n, k, held_k):
    from kernsight.redraw import Split

    def valid(selected, threshold):
        return (
            p.eligible
            and not p.veto & selected
            and all((selected & ~f).bit_count() >= threshold for f in p.against)
        )

    rows = [0] * 4
    for ids in combinations(range(p.size), n):
        mask = sum(1 << i for i in ids)
        first = valid(mask, k)
        last = valid(((1 << p.size) - 1) ^ mask, held_k)
        rows[(0 if first else 2) + int(not last)] += 1
    return Split(*rows)


def test_exact_two_batch_count_on_small_populations():
    from kernsight.redraw import partitions

    for x, y in combinations(range(16), 2):
        for veto in (0, 1, 5, 15):
            p = Ballots(tuple(range(4)), (x, y), veto)
            for n in range(1, 4):
                for k in range(1, n + 1):
                    for h in range(1, 5 - n):
                        assert partitions(p, n, k, h) == split_reference(p, n, k, h)


def test_two_batch_randomized_asymmetric_thresholds():
    from kernsight.redraw import partitions

    rng = Random(3136859)
    for _ in range(640):
        n = rng.randint(1, 9)
        k = rng.randint(1, n)
        h = rng.randint(1, 10 - n)
        table = tuple(rng.getrandbits(10) for _ in range(rng.randint(1, 7)))
        p = Ballots(tuple(range(10)), table, rng.choice((0, 0, 0, 16)), rng.random() > 0.1)
        both = partitions(p, n, k, h)
        assert both == split_reference(p, n, k, h)
        other = partitions(p, 10 - n, h, k)
        assert both.both == other.both
        assert both.first_only == other.second_only


def test_split_drops_no_veto_or_nonvote():
    from kernsight.redraw import partitions

    p = Ballots(tuple(range(5)), (3, 1), 4)
    assert partitions(p, 2, 1, 1).both == 0
    for args in [(5, 1, 1), (4, 1, 2), (3, 4, 1), (3, 2, True)]:
        with pytest.raises(ValueError):
            partitions(p, *args)
