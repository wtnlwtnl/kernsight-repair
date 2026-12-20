"""Worst-case count distances, reached with actual integer timing panels."""

from dataclasses import replace
from itertools import product

import pytest

from kernsight import counters as ct
from kernsight import deadlines as dd
from kernsight import grades, miss_counts, pilot


def panel(table, cases):
    rows = []
    for t, (one, two, job) in enumerate(table):
        e = (20 if one else 160, 20 if two else 160, 160 if job else 700, 20)
        clocks = [(300,) * 4, e, (160, 20, 160, 20), (100,) * 4]
        rows.append(
            pilot.Block(t, (0, 1, 2, 3), dict(enumerate(clocks)), dict.fromkeys(range(4), True))
        )
    rule = dd.Rule(4, 3, cases)
    plan = dd.Plan(rule, (150.0,) * 4, frozenset((-3, -2, -1)), 21, grades.Design(13, 10))
    return dd.Panel(plan, rows, dict.fromkeys(range(4), True))


def witness(n, h, m, mode):
    initial = ((11, 1),)  # i,j,o are met simultaneously by the first arm.
    if mode == "separate":
        a = [(i < h, True, i < h) for i in range(n)]
        b = [(i < (2 * n - m + 1) // 2, True, i >= (m + 1) // 2) for i in range(n)]
        return panel(a, initial), panel(b, ((10, 2),))
    r = h + m - n
    tail = min(n - h, r)
    a = [(i < h, i < h, True) for i in range(n)]
    b = [(i < h, i < n - m or i >= n - tail, True) for i in range(n)]
    return panel(a, initial), panel(b, ((9, 1), (10, 2)))


def check_full(p, h, m):
    assert miss_counts.check(p, h, m, 500).passed
    for j in range(16):
        a = p.rule.lookup(j)
        assert p.hits(a, j, 500) >= h
        if a == 3:
            assert min(p.misses(z, j, 500) for z in (1, 2)) >= m


def shift(s, e):
    return replace(s, arms=tuple(tuple(max(0, min(s.n, v + e)) for v in t) for t in s.arms))


def gap(s, t):
    return max(
        abs(x - y) for a, b in zip(s.arms, t.arms, strict=True) for x, y in zip(a, b, strict=True)
    )


def test_all_small_cutoffs_sharp_and_all_stages_at_five_points():
    for n in range(1, 11):
        for h, m in product(range(1, n + 1), repeat=2):
            if h + m <= n:
                continue
            if 2 * h + m <= 2 * n:
                p, q = witness(n, h, m, "linked")
                check_full(p, h, m)
                check_full(q, h, m)
                for mode in ("linked", "separate"):
                    assert ct.summarize(p, mode, 500) == ct.summarize(q, mode, 500)
                assert p.rule.lookup(3) != q.rule.lookup(3)
                with pytest.raises(ValueError):
                    ct.distances(n, h, m)
                continue
            for mode, dist in ct.distances(n, h, m).items():
                p, q = witness(n, h, m, mode)
                check_full(p, h, m)
                check_full(q, h, m)
                s, t = [ct.summarize(x, mode, 500) for x in (p, q)]
                assert gap(s, t) == dist
                e = (dist - 1) // 2
                # The bounded-error decoder is monotone in each field.
                for x, r in ((p, s), (q, t)):
                    assert ct.first_error(r, x.rule, h) > e
                    for y in (shift(r, e), shift(r, -e)):
                        for j in range(16):
                            assert y.requires_both(j, h, e) == (x.rule.lookup(j) == 3)
                assert ct.first_error(t, q.rule, h) == e + 1
                assert ct.first_error(s, p.rule, h) >= e + 1
                midpoint = replace(
                    s,
                    arms=tuple(
                        tuple((x + y) // 2 for x, y in zip(a, b, strict=True))
                        for a, b in zip(s.arms, t.arms, strict=True)
                    ),
                )
                assert max(gap(s, midpoint), gap(t, midpoint)) == e + 1
                assert any((p.rule.lookup(j) == 3) != (q.rule.lookup(j) == 3) for j in range(16))


@pytest.mark.parametrize("n,h,m", [(13, 10, 10), (16, 12, 12), (26, 19, 15), (20, 11, 19)])
def test_nontrivial_vote_gaps(n, h, m):
    for mode, dist in ct.distances(n, h, m).items():
        p, q = witness(n, h, m, mode)
        check_full(p, h, m)
        check_full(q, h, m)
        a, b = [ct.summarize(x, mode, 500) for x in (p, q)]
        assert gap(a, b) == dist


def test_forces_including_empty():
    assert ct.distances(13, 10, 10) == {"separate": 2, "linked": 4, "pairs": 7}
    for d in (2, 3, 4):
        for a, b in product(range((1 << d) - 1), repeat=2):
            if a & b in (a, b):
                continue
            for cases in ((), ((a, 1),), ((a, 1), (b, 2))):
                rule = dd.Rule(d, 3, cases)
                out = list(ct.forces(rule))
                for j in range(1 << d):
                    assert any(x & j == x for x in out) == (rule.lookup(j) == 3)
                assert len(out) == len(set(out))
                assert all(x & y != x for x in out for y in out if x != y)


def test_invalid_and_empty():
    s = ct.Summary(3, 2, "pairs", ((1, 1, 1, 0), (0, 0, 0, 0)))
    assert s.requires_both(0, 2)
    with pytest.raises(ValueError):
        replace(s, arms=((True, 1, 1, 1),) * 2)
    with pytest.raises(ValueError):
        replace(s, width=3)
    with pytest.raises(ValueError):
        s.requires_both(-1, 2)
    with pytest.raises(ValueError):
        s.requires_both(4, 2)
    with pytest.raises(ValueError):
        s.requires_both(0, 1, -1)
    with pytest.raises(ValueError):
        ct.distances(4, 2, 2)
    with pytest.raises(ValueError):
        ct.first_error(s, dd.Rule(2, 3, ((0, 1),)), 3)
    with pytest.raises(ValueError):
        list(ct.forces(dd.Rule(2, 1)))
    with pytest.raises(ValueError):
        ct.summarize(None, "pairs")
