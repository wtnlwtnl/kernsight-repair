"""A lower-bound family, exact Gram queries, and whole-panel comparisons."""

from __future__ import annotations

import random
from dataclasses import replace
from itertools import product

import pytest

from kernsight import deadlines as dd
from kernsight import grades, pilot
from kernsight import miss_counts as mc


def incidence(columns, first, n, h, job=0):
    asked = []
    assert all(0 <= x < 1 << (n - job) for x in columns)

    def query(i, j):
        assert i != j
        asked.append(tuple(sorted((i, j))))
        return (columns[i] | columns[j]).bit_count() + job

    t = mc.Table(n, job, tuple(x.bit_count() + job for x in columns), query)
    return mc.Crossing(t, h, tuple(range(first)), tuple(range(first, len(columns)))), asked


def validate(c, k, expected=None):
    result = c.basis()
    exact = c.direct()
    assert result.minimum == exact
    assert c.interval[0] <= exact <= c.interval[1]
    assert result.rank <= c.basis_limit
    assert result.calls <= c.budget
    if expected is not None:
        assert result.rank == expected
    x = mc.resolve((c,), k)
    assert x.passed == (exact >= k) and x.queries <= min(c.budget, c.direct_calls)
    assert x.decided_by_margins == (c.interval[0] >= k or c.interval[1] < k)


def test_two_tables_with_identical_marginals():
    # Common late rows 4..11, and a choice between row 0 (NO) and 2 (YES).
    base = sum(1 << v for v in range(4, 12))
    yes, calls = incidence((1, 2, base | 4, base | 8, base | 4), 2, 13, 10)
    no, _ = incidence((1, 2, base | 4, base | 8, base | 1), 2, 13, 10)
    assert yes.table.single == no.table.single and yes.interval == no.interval == (9, 10)
    assert yes.basis().minimum == 10
    assert len(calls) == len(set(calls)) == yes.budget
    assert no.basis().minimum == 9
    assert mc.resolve((yes,), 10).passed
    assert not mc.resolve((yes, no), 10).passed


def test_extrema_attained_even_with_job_misses():
    for n in range(1, 8):
        for h in range(1, n + 1):
            for job in range(n - h + 1):
                r = n - h - job
                for x, y in product(range(r + 1), range(n - job + 1)):
                    left = [(1 << a) - 1 for a in [r, x]]
                    right = [(1 << a) - 1 for a in [n - job, y]]
                    a, _ = incidence(left + right, 2, n, h, job)
                    b, _ = incidence(
                        left + [v << (n - job - v.bit_count()) for v in right], 2, n, h, job
                    )
                    assert a.table.single == b.table.single
                    assert (a.direct(), b.direct()) == a.interval
                    assert a.basis().minimum == a.interval[0]
                    assert b.basis().minimum == b.interval[1]


def test_nonorthogonal_fractional_coordinates():
    c, _ = incidence([3, 5, 6, 1, 7, 3, 4, 0, 1, 6, 14, 15], 8, 13, 10)
    validate(c, 3, expected=3)


def test_skipped_queries_and_zero_rank():
    c, asked = incidence([0, 0, 0, 13, 14, 3], 3, 13, 13)
    validate(c, 3, expected=0)
    asked.clear()
    assert c.basis().calls == 0
    assert not mc.resolve((c,), 3).passed
    assert not asked
    for y in (9, 10):
        x = mc.Crossing(mc.Table(13, 0, (0, y), lambda *_: pytest.fail("unneeded")), 10, (0,), (1,))
        assert mc.resolve((x,), 10).passed == (y >= 10)


def test_generated_counts_distinct_queries_and_wide_tables():
    rng = random.Random(27719)
    for n in (1, 5, 8, 13, 26, 40):
        for trial in range(40):
            h = rng.randint(1, n)
            job = rng.randint(0, n - h)
            x, y = rng.randint(1, 27), rng.randint(1, 16)
            t = [rng.getrandbits(n - job - h) for _ in range(x)]
            t.extend(rng.getrandbits(n - job) for _ in range(y))
            c, asked = incidence(t, x, n, h, job)
            out = c.basis()
            assert len(asked) == len(set(asked)) == out.calls
            validate(c, rng.randint(1, n))


def test_tight_rank_cost_uses_fewer_than_cross_product():
    r = 5
    columns = [1 << j for j in range(r)] + list(range(1 << r)) * 3
    c, q = incidence(columns, 56, 20, 15)
    measured = c.basis()
    assert len(q) == measured.calls == c.budget < c.direct_calls
    assert measured.rank == r and measured.minimum == 0


def test_decision_agrees_on_invalid_rows_hard_and_easy_ties_and_repeated_arms():
    rng = random.Random(272320)
    d = 4
    labels = [
        (),
        ((0, 1),),
        ((7, 1),),
        ((1, 1), (2, 1)),
        ((3, 1), (12, 2)),
        ((5, 1), (10, 2)),
        ((9, 1), (10, 2)),
        ((1, 1), (2, 2), (4, 2)),
    ]
    for k, n in ((3, 4), (4, 5), (10, 13)):
        for cases, bp in product(labels, [0, 500]):
            for attempt in range(18):
                rows = []
                for i in range(n):
                    vals = {0: (300,) * d, 3: (100,) * d}
                    for a in (1, 2):
                        t = next((v for v, b in cases if a == b), 0)
                        vals[a] = tuple(
                            (20 if t >> j & 1 else 160)
                            if rng.random() < 0.84
                            else rng.choice((20, 110, 145, 150, 155, 160, 600))
                            for j in range(d)
                        )
                    valid = {j: j == 0 or rng.random() > 0.01 for j in range(4)}
                    rows.append(pilot.Block(i, tuple(range(4)), vals, valid))
                plan = dd.Plan(
                    dd.Rule(d, 3, cases),
                    (150.0,) * d,
                    frozenset((-3, -2, -1)),
                    21,
                    grades.Design(13, 10),
                )
                panel = dd.Panel(plan, rows, {i: rng.random() > 0.05 for i in (1, 2, 3)})
                actual = mc.check(panel, k, k, bp)
                assert actual.passed == panel.complete(k, bp)
                for h, m in [(k, n), (n, k)]:
                    ok = True
                    for mask in range(16):
                        a = plan.rule.lookup(mask)
                        ok &= panel.good[a] and panel.hits(a, mask, bp) >= h
                        if a == 3:
                            ok &= min(panel.misses(j, mask, bp) for j in (1, 2)) >= m
                    assert mc.check(panel, h, m, bp).passed == ok


def test_bad_aggregate_queries():
    c, _ = incidence([1, 1, 1], 2, 10, 9)
    for wrong in (0, -1, 3, True, 1.1):
        with pytest.raises(ValueError):
            replace(c, table=replace(c.table, query=lambda i, j, v=wrong: v)).basis()
    # Pairwise counts in range, but dimension exceeds n-h.
    with pytest.raises(ValueError, match="Rank"):
        replace(c, table=replace(c.table, query=lambda i, j: 2)).basis()
    for x, y in [((0,), ()), ((0,), (0,)), ((1, 1), (2,)), ((0,), (3,))]:
        with pytest.raises(ValueError):
            replace(c, first=x, second=y)
    for bad in (1.0, True, -1, 11):
        with pytest.raises(ValueError):
            replace(c, h=bad)
    with pytest.raises(ValueError):
        replace(c.table, job=2)
    with pytest.raises(ValueError):
        mc.resolve((), 10)
    with pytest.raises(ValueError):
        mc.check(None, 10, 10)
