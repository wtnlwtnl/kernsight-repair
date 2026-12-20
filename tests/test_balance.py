"""Test sharp constants with feasible durations, disjoint lost votes and exact ties."""

import random
from fractions import Fraction

import pytest

from kernsight import balance as bl
from kernsight import deadlines as dd
from kernsight import grades, pilot


def plan(k=10):
    return dd.Plan(
        dd.Rule(3, 3, ((5, 1), (6, 2))),
        (3000.0, 3000.0, 9000.0),
        frozenset((-1, -2, -3)),
        21,
        grades.Design(13, k),
    )


def sample(index, left=4604, right=4604, background=6000):
    durations = {
        a: (2000 + (0 if a & 1 else left), 2000 + (0 if a & 2 else right), background)
        for a in range(4)
    }
    return pilot.Block(index, tuple(durations), durations, dict.fromkeys(durations, True))


def panel(p, rows):
    return dd.Panel(p, rows, dict.fromkeys(range(4), True))


def test_crossing_is_not_any_need_for_two_answers():
    assert bl.crossing_pairs(plan().rule) == ((0, 1, 1, 2),)
    assert bl.crossing_pairs(dd.Rule(3, 3, ((4, 1),))) == ()
    assert bl.crossing_pairs(dd.Rule(3, 1)) == ()
    assert bl.crossing_pairs(dd.Rule(3, 3, ((1, 1), (2, 2)))) == ((0, 1, 1, 2),)


def test_last_possible_bp_attained_with_additive_restoration():
    p = plan()
    rows = [sample(i) for i in range(13)]
    assert bl.ceiling(0) == Fraction(9, 8)
    assert bl.ceiling(396) > 1 > bl.ceiling(397)
    assert bl.ceiling(500) == Fraction(29, 30)
    assert panel(p, rows).level(10) == 397  # numerical radius 396
    counts = bl.witnesses(p, rows, 10, 396)
    assert counts["substitutions"]["both"] == {"free": 13, "fixed": 13}
    assert counts["counts"]["five"] == 13
    with pytest.raises(ValueError):
        bl.witnesses(p, rows, 10, 397)


def test_effects_and_imbalance():
    p = plan()
    better = [sample(i, 5500, 5500, 4000) for i in range(13)]
    assert panel(p, better).complete(10, 500)
    r = bl.witnesses(p, better, 10, 500)
    assert r["counts"]["fast"] == 13
    assert r["counts"]["negative"] == 0
    assert r["substitutions"]["both"]["free"] == 0
    slanted = [sample(i, 9500, 1500, 4000) for i in range(13)]
    assert not panel(p, slanted).complete(10, 500)


def test_intersection_bound_is_sharp():
    p = plan()
    rows = [sample(i) for i in range(7)]
    rows += [sample(7 + i, 6500, 2708) for i in range(3)]
    rows += [sample(10 + i, 2708, 6500) for i in range(3)]
    assert panel(p, rows).complete(10, 396)
    assert bl.witnesses(p, rows, 10, 396)["counts"]["jobs"] == 7


def test_four_and_five_conditions_can_bind():
    for k in (10, 11, 12, 13):
        p = plan(k)
        rows = []
        for i in range(13):
            base = sample(i)
            times = dict(base.elapsed)
            # Each of five required conditions independently fails on n-k
            # consecutive rows, wrapping only after all rows have a failure.
            for j in range(5):
                if i not in [v % 13 for v in range(j * (13 - k), (j + 1) * (13 - k))]:
                    continue
                if j < 2:
                    times[1 << j] = base.elapsed[0]
                elif j < 4:
                    times[1 << (j - 2)] = base.elapsed[3]
                else:
                    times[3] = base.elapsed[0]
            rows.append(pilot.Block(i, base.order, times, base.valid))
        assert panel(p, rows).complete(k)
        counts = bl.witnesses(p, rows, k, 0)["counts"]
        assert counts["jobs"] == 2 * k - 13
        assert counts["four"] == 4 * k - 3 * 13
        assert counts["five"] == max(0, 5 * k - 4 * 13)


def test_caps_strict_savings_and_random_rows():
    assert not bl.Totals(200, 160, 149, 100, Fraction(140)).feasible(0)
    assert bl.Totals(200, 150, 149, 100, Fraction(100)).feasible(0)
    gen = random.Random(69197)
    for _ in range(600):
        t = bl.Totals(
            *(gen.randrange(100, 500) for _ in range(4)), Fraction(gen.randrange(200, 600), 2)
        )
        r = gen.randint(0, 2000)
        assert t.direct(r) == t.feasible(r)
        if t.feasible(r):
            assert t.feasible(r, free_time=True)


@pytest.mark.parametrize("bp", [-1, 2001, 1.5, True])
def test_bad_margin(bp):
    with pytest.raises(ValueError):
        bl.ceiling(bp)
