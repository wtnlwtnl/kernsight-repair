"""Enumeration of all short vote paths and independent power computations."""

from __future__ import annotations

from fractions import Fraction
from itertools import product
from math import comb

import pytest

from kernsight import shadow as s


def first(bits, d):
    return next((t for t in range(d, len(bits) + 1) if all(bits[t - d : t])), None)


@pytest.mark.parametrize("d", [1, 2, 3, 4, 7])
def test_prefix_bound_sharp_and_monotone(d):
    h = 8
    rates = [Fraction(10 - i, 20) for i in range(h - d + 1)]
    bounds = s.risk(d, rates, horizon=h)
    for m in range(h + 1):

        def cost(bits, m=m):
            t = first((*bits, *([1] * (h - len(bits)))), d)
            return Fraction(0) if t is None else Fraction(1) if t <= m else rates[t - d]

        values = {bits: cost(bits) for bits in product([0, 1], repeat=m)}
        assert sum(values.values()) / 2**m == bounds[m]
        assert sum(first(k, d) is not None for k in values) == 2**m * s.crossings(d, h)[m]
        for bits, v in values.items():
            assert all(v <= values[bits[:i] + (1,) + bits[i + 1 :]] for i in range(len(bits)))


def test_makes_guarantee_only_for_joint_designs():
    assert s.crossings(7)[-1] > s.ALPHA > s.crossings(8)[-1] > s.ALPHA / 2 > s.crossings(9)[-1]
    assert s.crossings(8)[-1] == Fraction(2293, 65536)
    for method in s.METHODS:
        if method == "bet":
            assert max(s.rates(method)) <= s.ALPHA / 2
            continue
        bound = s.risk(s.minimum(method), s.rates(method))
        assert (max(bound) <= s.ALPHA) == (method not in ("fast", "loose"))
    assert max(s.risk(8, s.rates("coupled"))) == Fraction(52291, 1048576)
    assert s.risk(8, s.rates("loose"))[16] == Fraction(67919, 1048576)
    assert max(s.risk(8, [s.constant_cap()] * 17)) == s.ALPHA


def independent(n, k, a, b):
    return Fraction(sum(comb(n, j) * a**j * (b - a) ** (n - j) for j in range(k, n + 1)), b**n)


@pytest.mark.parametrize("limit", [5, 14, 29])
def test_exact_power_frontier(limit):
    rows = [
        (independent(n, k, 1, 2), independent(n, k, 4, 5), n, k)
        for n in range(1, limit + 1)
        for k in range(1, n + 1)
    ]
    frontier = s.frontier(limit)
    for tail, power, n, k in rows:
        if tail > s.ALPHA:
            continue
        top = s.optimal(limit, tail)
        assert (top.tail(s.ALT), -top.n) >= (power, -n)
        assert top.tail(s.NULL) <= tail
        assert 3 * top.k > 2 * top.n
    for alpha, p, plan in frontier:
        best = max((x, -m, c) for f, x, m, c in rows if f <= alpha)
        assert (p, -plan.n, plan.k) == best


def test_objective_breakpoint():
    early = s.designs("coupled", 16)
    late = s.designs("coupled", 17)
    assert [(d.n, d.k) for d in (*early, *late)] == [(28, 19), (13, 10), (29, 20), (14, 11)]
    assert s.risk(8, s.rates("coupled"))[8] == max(s.risk(8, s.rates("coupled")))
    # A 19/28 test at 17 can't follow a 10/13 test at 16.
    altered = list(s.rates("coupled"))
    altered[9] = early[0].tail(s.NULL)
    assert s.risk(8, altered)[9] > s.ALPHA
    assert early[0].tail(s.ALT) - late[0].tail(s.ALT) < early[1].tail(s.ALT) - late[1].tail(s.ALT)


def test_wealth_one_account_per_start():
    for bits in (
        [True] * 24,
        [False] * 24,
        [True] * 7 + [False] * 2 + [True] * 15,
        [True, False] * 12,
    ):
        watch = s.Watch()
        crossed = None
        for t, v in enumerate(bits, 1):
            info = watch.add(v)
            total = 0
            for j in range(17):
                suffix = bits[j:t]
                total += 2 ** len(suffix) * int(all(suffix))
                total += Fraction(8, 5) ** sum(suffix) * Fraction(2, 5) ** (
                    len(suffix) - sum(suffix)
                )
            assert watch.wealth == total / 34
            if watch.wealth >= 40 and crossed is None:
                crossed = t
            assert info["bet"] == crossed
            for d in (2, 8, 9):
                assert info[d] == first(bits[:t], d)
        with pytest.raises(ValueError):
            watch.add(False)


def test_strict_pressure_and_single_vote():
    ref = s.Reference.from_times([[100, 100]] * 16)
    assert ref.pressure((125, 125)) == 1
    assert ref.pressure((50, 150)) == 1
    assert not ref.vote((125, 125), (1, 1))
    assert ref.vote((10, 151), (1, 1))
    assert not ref.vote((1, 151), (151, 1))
    assert ref.vote((1, 152), (151, 1))
    for a, b in product(((40, 200), (100, 100), (190, 50), (266, 199)), repeat=2):
        assert ref.vote(a, b) + ref.vote(b, a) <= 1
    assert ref.rank([((400, 160), (380, 1))] * 8) == (1, 0)
    assert ref.rank([((300, 300), (1, 1))] * 8) == (0, 1)
    with pytest.raises(ValueError):
        ref.rank([((120, 120), (115, 120))] * 8)
    assert s.Reference.from_times([[2]] * 8 + [[3]] * 8).twice == (5,)


def test_design_fails_closed():
    for f, args in [
        (s.survivors, (0,)),
        (s.survivors, (5, 4)),
        (s.risk, (8, [s.ALPHA] * 16)),
        (s.risk, (8, [Fraction(0)] + [s.ALPHA] * 16)),
        (s.risk, (8, [0.05] * 17)),
        (s.designs, ("coupled", 7)),
        (s.designs, ("coupled", 25)),
        (s.designs, ("other", 17)),
        (s.optimal, (3, s.ALPHA)),
        (s.optimal, (5, Fraction(1, 100))),
        (s.Watch().add, (0,)),
        (s.Reference.from_times, ([[1]] * 15,)),
        (s.Reference.from_times, ([[1]] * 15 + [[1, 1]],)),
        (s.Reference.from_times, ([[True, 2]] * 16,)),
        (s.Reference((5, 6)).pressure, ([1, 0],)),
    ]:
        with pytest.raises(ValueError):
            f(*args)
