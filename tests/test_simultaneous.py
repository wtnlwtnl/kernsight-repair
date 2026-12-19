from fractions import Fraction

import pytest

from kernsight import grades, pilot
from kernsight import simultaneous as sim
from kernsight.minimal import Target

GOAL = Target((120, 120, 120), (0, 1))


def row(i, hits, invalid=()):
    return pilot.Block(
        i,
        tuple(range(8)),
        {j: (60 if j in hits else 130,) * 3 for j in range(8)},
        {j: j not in invalid for j in range(8)},
    )


def test_critical_points_and_error_check():
    for d, plan, naive in [(2, (18, 14), (18, 13)), (3, (11, 10), (11, 9))]:
        assert sim.design(d) == grades.Design(*plan)
        assert sim.design(d, False) == grades.Design(*naive)
        corrected = sim.fair_null(d, True)
        assert corrected["any_pass"] <= corrected["bound"] <= 0.05
        assert sim.fair_null(d, False)["any_singleton"] > 0.05
        f = d * (d + 1) // 2
        assert sim.design(d).tail(Fraction(1, 2)) * f <= Fraction(1, 20)
    with pytest.raises(ValueError):
        sim.design(4)


def test_order_and_different_statements():
    all_rows = [row(i, {3, 6}) for i in range(11)]
    a = sim.decide(all_rows, GOAL, (0, 1, 2))
    assert a.claim == grades.Level.MATCHED and a.mask == 3 and a.executions == 77
    assert sim.decide(all_rows, GOAL, (2, 1, 0)).mask == 6
    all_rows[0] = row(0, {1, 3, 6})
    all_rows[1] = row(1, {2, 3, 6})
    assert sim.decide(all_rows, GOAL, (0, 1, 2)).claim == grades.Level.MINIMAL
    assert sim.decide(all_rows, GOAL, (0, 1, 2), "joint").mask == 6
    all_rows[2] = row(2, {3, 6}, (1,))
    assert sim.decide(all_rows, GOAL, (0, 1, 2)).mask == 6
    assert sim.decide(all_rows, GOAL, (0, 1, 2), "pass").mask == 3
    all_rows[3] = row(3, {3, 6}, (3,))
    assert sim.decide(all_rows, GOAL, (0, 1, 2), "pass").mask == 6
    with pytest.raises(ValueError):
        sim.decide(all_rows + all_rows[:1], GOAL, (0, 1, 2))


def test_unequal_power_is_part_of_the_comparison():
    batch = [row(i, {1} if i < 9 else set()) for i in range(11)]
    assert sim.decide(batch, GOAL, (0, 1, 2)).mask == 0
    assert sim.decide(batch, GOAL, (0, 1, 2), corrected=False).mask == 1
    assert not sim.decide([row(i, ()) for i in range(18)], GOAL, (2, 0)).mask
