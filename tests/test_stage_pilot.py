"""Exact coverage, single arbitrary timing errors and real confirmation boundaries."""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from itertools import combinations, permutations

import pytest

from kernsight import deadlines as dd
from kernsight import minimal, pilot
from kernsight import stage_pilot as sp


def observed(rank, *, width=7, once=False):
    rows = []
    for tok, arms in enumerate(sp.schedule(rank, once=once)):
        values = {a: clock(a, tok, width) for a in arms}
        order = tuple(reversed(arms)) if tok != 1 else arms
        rows.append(pilot.Block(tok, order, values, dict.fromkeys(arms, True)))
    return rows


def clock(a, tok, width):
    return tuple(10_000 * (tok + 1) + (1000 if a & (1 << i) else 0) + 17 * i for i in range(width))


def test_distinct_views_and_exact_coverage_for_noncontiguous_edits():
    for p in range(3, 6):
        for rank in permutations((0, 2, 4, 5, 6), p):
            views = sp.schedule(rank)
            counts = Counter(x for row in views for x in row)
            assert counts[0] == 3 and counts.total() == {3: 21, 4: 25, 5: 28}[p]
            assert set(counts) == {0, *pilot.family(rank)}
            for row in views:
                assert len(set(row)) == len(row)
                for i in rank:
                    assert sum(1 for a in row if a & (1 << i)) == 3
            assert {v for a, v in counts.items() if a.bit_count() == 1} == {{3: 3, 4: 2, 5: 1}[p]}
            if p == 5:
                assert {v for a, v in counts.items() if a.bit_count() == 2} == {2}
    # Cost lower bound for arbitrary singleton/pair counts at five and six.
    for p in (5, 6):
        plans = [3 + x + y for x in range(p, 40) for y in range(40) if x + 2 * y >= 9 * p]
        assert min(plans) == 3 + 5 * p
    assert min(plans) + 52 > 80


@pytest.mark.parametrize("rank", [(2, 4, 0), (0, 2, 5, 1), (1, 2, 4, 5, 0)])
def test_arbitrary_bad_execution_at_every_position(rank):
    data = observed(rank)
    expected = [{a: clock(a, t, 7) for a in (0, *pilot.family(rank))} for t in range(3)]
    for t, row in enumerate(data):
        for x in row.order:
            for error in (1, 10**85):
                changed = data.copy()
                changed[t] = replace(row, elapsed=row.elapsed | {x: (error,) * 7})
                decoded = sp.forecast(changed, rank)
                assert [f.costs for f in decoded] == expected
                assert all(not isinstance(f, pilot.Block) for f in decoded)


def test_nonrepeated_schedule_cannot_guarantee_correction():
    rank = tuple(range(5))
    data = observed(rank, once=True)
    assert sum(len(row.order) for row in data) == 28
    t, arm, index = next(
        (t, selected, i)
        for t, x in enumerate(data)
        for i in rank
        if len(selected := [a for a in x.order if a & (1 << i)]) == 2
    )
    out = []
    for truth, fault in [(100, 0), (140, 1)]:
        row = data[t]
        update = {}
        for a in arm:
            z = list(row.elapsed[a])
            z[index] = truth if a != arm[fault] else 240 - truth
            update[a] = tuple(z)
        out.append(replace(row, elapsed=row.elapsed | update))
    assert out[0] == out[1]
    data[t] = out[0]
    assert sp.forecast(data, rank, "once")[t].costs[1 << index][index] == 120


def fixture(rank, broken):
    rows = observed(rank, width=5)
    slow = set(broken)

    def times(a):
        return tuple(280 if i in slow and not a >> i & 1 else 100 for i in range(5))

    rows = [replace(x, elapsed={a: times(a) for a in x.order}) for x in rows]
    return rows, times, minimal.Target((150.0,) * 5, rank[:2])


@pytest.mark.parametrize("r", [(2, 0, 1), (2, 0, 1, 4), (2, 0, 1, 4, 3)])
def test_measured_times_not_forecasts_determine_return(r):
    last = r[-1]
    rows, times, target = fixture(r, (last, r[-2]))
    choice = sp.choose(rows, target, r)
    p = choice.rule
    assert p.rule.default == (1 << last) | (1 << r[-2])
    assert p.cost == {3: 73, 4: 77, 5: 80}[len(r)] and not p.job_only
    assert len(p.rule.cases) == 2
    values = {a: times(a) for a in p.arms}
    valid = dict.fromkeys(p.arms, True)
    fresh = [pilot.Block(t + 100, p.arms, values, valid) for t in range(13)]
    assert p.confirm(fresh, valid).level >= 1
    with pytest.raises(ValueError):
        p.confirm(sp.forecast(rows, r), valid)
    with pytest.raises(ValueError):
        p.confirm([replace(fresh[0], token=1), *fresh[1:]], valid)
    assert p.confirm(fresh, valid | {1 << last: False}).level == 0
    changed = [replace(b, elapsed=values | {p.rule.default: times(0)}) for b in fresh]
    assert p.confirm(changed, valid).level < 0
    with pytest.raises(ValueError):
        p.confirm_job(fresh, valid)
    q = sp.choose(rows, target, r, job=True).rule
    assert q.rule.default == (1 << r[-2])
    calls = [
        pilot.Block(t + 100, q.arms, {a: times(a) for a in q.arms}, dict.fromkeys(q.arms, True))
        for t in range(26)
    ]
    assert q.confirm_job(calls, valid) == q.rule.default
    with pytest.raises(ValueError):
        q.confirm(calls, valid)


def test_old_and_projected_agree_when_exact():
    for rank in permutations(range(3)):
        for broken in [(), *combinations(range(3), 1), *combinations(range(3), 2), (0, 1, 2)]:
            rows, _, target = fixture(rank, broken)
            old = dd.plan(rows, target, rank)
            for mode in ("pool", "raw", "repeat"):
                c = sp.choose(rows, target, rank, mode)
                assert bool(c) == bool(old)
                if old:
                    assert c.rule.rule == old.rule and c.rule.design == old.design
            if len(broken) == 1:
                assert sp.choose(rows, target, rank, "rotate") is None


def test_any_invalid_pilot_vetoes_sparse_projection():
    for rank in ((0, 1, 2), (0, 1, 2, 3), (0, 1, 2, 3, 4)):
        rows, _, target = fixture(rank, [0])
        rows[0] = replace(rows[0], valid=rows[0].valid | {1: False})
        if len(rank) == 3:
            assert sp.forecast(rows, rank) == sp.forecast(rows, rank, "raw")
        else:
            assert sp.choose(rows, target, rank) is None


def test_refuse_missing_changed_or_extra_observations():
    r = tuple(range(5))
    x = observed(r)
    for wrong in ([x[0], x[1], x[0]], x[1:], x + [x[2]], [x[0].restrict(x[0].order[1:]), *x[1:]]):
        with pytest.raises(ValueError):
            sp.forecast(wrong, r)
    with pytest.raises(ValueError):
        sp.forecast(x, r, "raw")
    with pytest.raises(ValueError):
        sp.forecast(x, r, "once")
    with pytest.raises(ValueError):
        sp.forecast(x, tuple(range(6)))
    with pytest.raises(ValueError):
        sp.schedule((0, 1, 1))


def test_do_not_shorten_confirmation_or_mutate_tokens():
    from kernsight import grades

    r = (0, 1, 2, 3, 4)
    rows, _, target = fixture(r, [4])
    plan = sp.choose(rows, target, r).rule
    for kw in [
        {"design": grades.Design(5, 5)},
        {"tokens": {0, 1, 2}},
        {"limits": (float("nan"),) * 5},
    ]:
        with pytest.raises(ValueError):
            replace(plan, **kw)


def test_matched_random_reversal_keeps_the_same_cost():
    from kernsight import serial

    r = (0, 1, 2, 3, 4)
    for bad in ([3], [3, 4]):
        rows, _, target = fixture(r, bad)
        plan = sp.choose(rows, target, r).rule
        ordered = serial.prepare(plan, 9)
        assert ordered.cost == plan.cost == 80
        assert ordered.rule == plan.rule and ordered.tokens == plan.tokens
        assert ordered.design.k > plan.design.k and ordered.design.n == plan.design.n
