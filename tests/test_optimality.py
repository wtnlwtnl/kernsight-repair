"""Exhaust finite tables and transcripts without invoking any online pruning routine."""

from collections import defaultdict
from itertools import product
from math import comb

import pytest

from kernsight import optimality, ranges


def level(flat, width, k):
    if None in flat:
        return -1
    return min(sorted(flat[j::width], reverse=True)[k - 1] for j in range(width))


@pytest.mark.parametrize("n,m,last", [(3, 2, 1), (2, 3, 1), (3, 1, 2)])
def test_all_short_transcripts(n, m, last):
    alphabet = tuple(range(-1, last + 1))
    space = tuple(product(*(alphabet if i % m else (*alphabet, None) for i in range(n * m))))
    cells = [tuple(i for i in range(n * m) if bits & (1 << i)) for bits in range(2 ** (m * n))]
    # One control per request with any measured cell.
    costs = [len(w) + len({i // m for i in w}) for w in cells]
    for k in range(1, n + 1):
        ans = {a: level(a, m, k) for a in space}
        forced = defaultdict(set)
        oracle = dict.fromkeys(space, n * (m + 1))
        for mask, cost in zip(cells, costs, strict=True):
            possible = defaultdict(set)
            for a, value in ans.items():
                possible[tuple(a[j] for j in mask)].add(value)
            for a in space:
                if len(possible[tuple(a[j] for j in mask)]) == 1:
                    oracle[a] = min(oracle[a], cost)
        for a, old in ans.items():
            for i in range(len(a)):
                alt = (
                    a[:i] + ((last if a[i] != last else (None if i % m == 0 else -1)),) + a[i + 1 :]
                )
                if old != ans[alt]:
                    forced[a[: (i // m) * m]].add(i % m)
        for a in space:
            rows = [tuple(-1 if x is None else x for x in a[t : t + m]) for t in range(0, n * m, m)]
            veto = [x is None for x in a[::m]]
            assert optimality.certificate(rows, k, veto, last) == oracle[a]
            requested = optimality.compulsory(rows, k, veto, last)
            assert sum(len(row) + 1 for row in requested if row) >= oracle[a]
            assert requested == tuple(tuple(sorted(forced[a[: i * m]])) for i in range(n))


def test_fair_orbit_at_every_used_horizon():
    for n in (*range(1, 46), 100):
        k = ranges.threshold(n)
        for hits in range(n + 1):
            x, y = optimality.least_favorable(n, hits)
            assert (x * 20 > y) == (hits < k)
            if hits:
                prev, _ = optimality.least_favorable(n, hits - 1)
                assert prev - x == comb(n, hits - 1)


def test_no_hindsight_omission_of_required_veto():
    rows = [[3, 2, 1], [3, 2, 1], [3, 2, 1]]
    assert optimality.certificate(rows, 2, [False] * 3, 3) == 10
    assert optimality.compulsory(rows, 2, [False] * 3, 3) == (
        (0, 1, 2),
        (0, 1, 2),
        (0,),
    )
    with pytest.raises(ValueError):
        optimality.compulsory(rows, 2, [True] * 3, 3)


@pytest.mark.parametrize("n,k", [(13, 10), (16, 12), (26, 18)])
def test_sharp_price_of_reporting_a_range(n, k):
    # The nominee takes 50, with control fixed to 100 and total cap 150.
    # Each smaller option initially takes 100, then exactly 80.
    g = ranges.Geometry(150.0)
    winner = g.score((100,), (50,))[0]
    miss = [g.score((100,), (t,))[1] for t in [100] * (k - 1) + [80] * (n - k + 1)]
    assert set(miss) == {1, ranges.LAST}
    v = [[winner, m, m] for m in miss]
    point = optimality.compulsory([[0, 0, 0]] * n, k, [False] * n, 0)
    full = optimality.compulsory(v, k, [False] * n)
    assert sum(len(s) - len(p) for s, p in zip(full, point, strict=True)) == 2 * (n - k)
    assert ranges.level(v, k) == 1
