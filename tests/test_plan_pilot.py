"""Check exact schedules independently of SQLite and of the optimized solver."""

from __future__ import annotations

import itertools
import random
from dataclasses import replace

import pytest

from kernsight import minimal, pilot
from kernsight import plan_pilot as equiv
from kernsight import stage_pilot as sp


def all_actions(r):
    return (0, *pilot.family(r))


def blocks(r):
    return {a: tuple(int(a >> j & 1) for j in range(6)) for a in all_actions(r)}


def readings(s):
    return [
        pilot.Block(
            t,
            tuple(reversed(arms)),
            {
                a: tuple(120 + t * 300 + 17 * label[s.versions.index(a)] for label in s.columns)
                for a in arms
            },
            dict.fromkeys(arms, True),
        )
        for t, arms in enumerate(s.rows)
    ]


def exhaustive(n, cond):
    universe = (1 << n) - 1
    rows = [m for m in range(1 << n) if all((m & g).bit_count() >= k for g, k in cond)]
    return min(
        a.bit_count() + b.bit_count() + c.bit_count()
        for a, b, c in itertools.combinations_with_replacement(rows, 3)
        if a | b | c == universe
    )


def test_every_small_partition_and_repeated_constraint():
    # Enumerate set partitions in restricted growth order (installed version included).
    def visit(a):
        if len(a) == 6:
            yield a
        else:
            for i in range(max(a) + 2):
                yield from visit((*a, i))

    seen = 0
    for col in visit((0,)):
        for depth in (1, 2, 3):
            mask = equiv._requirements((col, col), depth)
            target = exhaustive(5, mask)
            value, a, b, c = equiv._solve(5, mask)
            assert value == target and a | b | c == 31
            assert all((x & m).bit_count() >= k for m, k in mask for x in (a, b, c))
            for x in (a, b):
                for i in range(5):
                    if x & (1 << i):
                        assert not all((x & m & ~(1 << i)).bit_count() >= k for m, k in mask)
        seen += 1
    assert seen == 203


def test_random_overlapping_partition_constraints_against_all_triples():
    rng = random.Random(55262)
    for _ in range(60):
        cols = [tuple(rng.randrange(3) for i in range(7)) for _ in range(2)]
        mask = equiv._requirements(cols, rng.choice((1, 2, 3)))
        assert exhaustive(6, mask) == equiv._solve(6, mask)[0]


@pytest.mark.parametrize("r", [(2, 1, 4), (2, 1, 4, 0), (2, 1, 4, 0, 5)])
def test_matches_independent_cost_and_corrects_each_single_bad_execution(r):
    states = blocks(r)
    s = equiv.design(r, states)
    assert s.feasible and s.local and s.minimum == {3: 21, 4: 23, 5: 28}[len(r)]
    data = readings(s)
    assert sum(len(t.order) for t in data) == (21 if len(r) == 3 else 28)
    for i, row in enumerate(data):
        for a in row.order:
            bad = data.copy()
            bad[i] = replace(row, elapsed=row.elapsed | {a: (1,) * 6})
            result = equiv.forecast(bad, s)
            for q in s.versions:
                assert result[i].costs[q] == tuple(120 + i * 300 + 17 * k for k in states[q])
    failed = data.copy()
    failed[0] = replace(data[0], valid=data[0].valid | {s.rows[0][1]: False})
    if len(r) == 3:
        assert equiv.forecast(failed, s) == sp.forecast(failed, r, "raw")
    else:
        assert not equiv.forecast(failed, s)


def test_nonlocal_interference_prediction_and_rare_representatives():
    r = (0, 1, 2)
    # Query zero changes with 1 and 2. Two observations share the first state.
    states = blocks(r)
    for a, v in states.items():
        states[a] = (a & 6, *v[1:])
    scheme = equiv.design(r, states)
    assert not scheme.local
    data = readings(scheme)
    a = data[0]
    data[0] = replace(a, elapsed=a.elapsed | {1: (161, *a.elapsed[1][1:])})
    rare = equiv.forecast(data, scheme, keep_rare=True)
    assert rare[0].costs[1][0] == 161 and rare[0].costs[0][0] == 120
    assert equiv.forecast(data, scheme)[0].costs[1][0] == 141
    with pytest.raises(ValueError):
        equiv.forecast([a, a, a], scheme)


def test_infeasible_even_without_redundancy():
    r = tuple(range(5))
    labels = {a: (a,) * 5 for a in all_actions(r)}
    for d in (1, 2, 3):
        s = equiv.design(r, labels, d)
        assert not s.local and not s.feasible and s.minimum == 48
        with pytest.raises(ValueError):
            equiv.forecast([], s)
    for bad in ([0, 1], tuple(range(6)), (1, 0, 5), (2, 2, 2)):
        with pytest.raises(ValueError):
            equiv.design(bad, labels)
    with pytest.raises(ValueError):
        equiv.design(r, labels, 0)


def test_actual_decision_and_no_confirmation_reuse():
    r = (0, 1, 2, 3, 4)
    s = equiv.design(r, blocks(r))
    x = readings(s)

    def cost(a):
        return tuple(460 if i in (3, 4) and not a >> i & 1 else 100 for i in range(6))

    rows = [replace(t, elapsed={a: cost(a) for a in t.order}) for t in x]
    pick = equiv.choose(rows, minimal.Target((150.0,) * 6, r[:2]), s)
    assert pick.rule.cost == 80 and pick.rule.rule.default == 24
    with pytest.raises(ValueError):
        pick.rule.confirm(rows, {})
