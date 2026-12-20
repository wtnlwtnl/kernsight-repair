from fractions import Fraction

import pytest

from kernsight import deadlines, grades, order_rule, pilot, serial
from kernsight import order_range as boxes


def data(scores, *, t=8, arm=3):
    panels = []
    coins = []
    rule = deadlines.Rule(2, arm)
    p = deadlines.Plan(rule, (7500, 7500), frozenset([-3, -2, -1]), 21, grades.FIXED)
    p = serial.prepare(p, t)
    for i, score in enumerate(scores):
        turn = order_rule.Orientation(p.arms, i % 2)
        times = {a: (10000, 10000) for a in p.arms}
        times[0] = (5000, 5000)
        times[arm] = (4000, 3999 - score)
        panels.append(pilot.Block(i, turn.order, times, dict.fromkeys(times, True)))
        coins.append(turn)
    return p, t, panels, dict.fromkeys(p.arms, True), coins


@pytest.mark.parametrize("t", [8, 15, 16, 18, 19, 23, 24])
def test_radius_keeps_nominal(t):
    args = data([621] * 12 + [-1], t=t)
    result = boxes.confirm(*args)
    assert result.nominal == serial.confirm(*args)
    assert result.scores == (621,) * 12 + (-1,)
    assert result.radius_bp == 621
    assert result.recommend(2, 621) == 3
    assert not result.recommend(3, 622)
    assert not result.recommend(0, opposite=True)
    with pytest.raises(ValueError):
        result.recommend(0, 1, opposite=True)
    assert Fraction(1, 20) > boxes.price(t) >= serial.price(t)


def test_no_implied_joint_witness():
    # Each singleton spoils its own miss once, on two different rows.
    args = data([600] * 13)
    for j in (1, 2):
        args[2][j].elapsed[j] = (1000, 1000)
    result = boxes.confirm(*args)
    assert result.nominal.level == 1 and result.nominal.minimum == 12
    assert result.radius_bp == 0 and result.scores.count(600) == 11
    assert result.recommend(3) == 3 and not result.recommend(3, 1)


def test_invalid_and_veto():
    p, t, rows, guards, ori = data([600] * 13)
    rows[0].valid[2] = False
    assert boxes.confirm(p, t, rows, guards, ori).scores[0] == -1
    guards[3] = False
    r = boxes.confirm(p, t, rows, guards, ori)
    assert not r.radius_bp and not r.nominal.level and not r.recommend(0)
    with pytest.raises(ValueError):
        boxes.confirm(p, t, rows, guards, [ori[1], ori[0], *ori[2:]])
    with pytest.raises(ValueError):
        boxes.confirm(p, t, rows[:12], guards, ori)
    with pytest.raises(ValueError):
        r.recommend(0, True)


def test_two_resolutions():
    scores = [590] * 20 + [350] + [0] * 5
    early = boxes.confirm(*data(scores, arm=1))
    assert early.radius_bp == 500
    # A successful coarser point also answers the finer queries below it.
    assert early.recommend(2, 497) == 1
    late = boxes.confirm(*data(scores, arm=1, t=16))
    assert late.radius_bp == 300
    assert boxes.confirm(*data([444] * 22 + [0] * 4, arm=1, t=24)).radius_bp == 444
    assert boxes.confirm(*data([2000] * 26, arm=1)).radius_bp == 2000


def test_width():
    for t, cap in [(15, 16), (16, 12), (18, 12), (19, 4), (24, 4)]:
        assert boxes.grid(t, cap) == ((1, 12),)
        assert boxes.grid(t, cap + 1) == ((1, 13),)
    for t, c in [(0, 1), (8, 2), (8, 0), (25, 3)]:
        with pytest.raises(ValueError):
            boxes.grid(t, c)
    for s, m in [
        ([True], ((1, 1),)),
        ([-2], ((1, 1),)),
        ([], ()),
        ([1], ()),
        ([1], ((1, 2),)),
        ([1], ((3, 1),)),
    ]:
        with pytest.raises(ValueError):
            boxes.endpoint(s, m)


def test_protect_one_threshold():
    from kernsight.priority import Priority

    choice = Priority(500)
    trial = data([640] * 11 + [180, -1])
    old = boxes.confirm(*trial)
    new = choice.confirm(*trial)
    assert old.nominal == new.nominal and old.radius_bp == 180
    assert new.radius_bp == 500
    assert new.recommend(3, 500) == 3 and not new.recommend(3, 501)
    trial[3][3] = False
    assert choice.confirm(*trial) == boxes.confirm(*trial)
    # At t = 24, 11 observed passes on one nominal condition are insufficient.
    late = data([640] * 11 + [-1, -1], t=24)
    assert not choice.confirm(*late).nominal.level
    assert not choice.confirm(*late).radius_bp
    assert choice.confirm(*data([640] * 11 + [0, 0], t=24)).radius_bp == 500
