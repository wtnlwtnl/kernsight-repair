"""Separate integer audit, adverse ties, assessment orders and comparator budgets."""

from dataclasses import replace
from fractions import Fraction
from random import Random

import pytest

from kernsight import deadlines, grades, order_game, order_rule, pilot, serial
from scripts import order_range_study as a

PAIR = deadlines.Rule(2, 3)


def plan(rule=PAIR, limits=(7500, 7500)):
    return deadlines.Plan(rule, limits, frozenset((-3, -2, -1)), 21, grades.FIXED)


def row(i, *, bit=0, times=None):
    values = {0: (5000, 5000), 1: (5000, 5000), 2: (5000, 5000), 3: (4000, 3499)}
    values.update(times or {})
    turn = order_rule.Orientation(plan().arms, bit)
    return pilot.Block(i, turn.order, values, dict.fromkeys(values, True))


def test_closed_deadline_and_open_saving():
    p = plan()
    assert min(a.independent(p, row(0))) == 500
    # At 20% exactly a smaller action fails. Easing by 1 bp recovers it.
    assert min(a.independent(p, row(1, times={1: (4000, 4000)}))) == 0
    assert min(a.independent(p, row(1, times={3: (4000, 4000)}))) == -1
    assert min(a.independent(plan(limits=(4000, 7500)), row(1))) == 0
    assert min(a.independent(plan(limits=(2000, 3750)), row(1), area=2 * a.AREA)) == 0
    with pytest.raises(ValueError):
        a.independent(p, row(1), area=False)


@pytest.mark.parametrize(
    "rule",
    [
        deadlines.Rule(3, 1),
        deadlines.Rule(3, 6),
        deadlines.Rule(3, 3, ((6, 2),)),
        deadlines.Rule(3, 5, ((5, 1), (3, 4))),
    ],
)
def test_dense_integer_masks_against_panel(rule):
    rng = Random(384160)
    p = plan(rule, (5000, 3500.25, 9500))
    gs = dict.fromkeys(p.arms, True)
    for area in [a.AREA, 960 * 540, a.AREA - 1]:
        scaled = replace(p, limits=tuple(Fraction(x) * area / a.AREA for x in p.limits))
        group = []
        for j in range(19):
            times = {arm: tuple(rng.randint(150, 9200) for _ in range(3)) for arm in p.arms}
            times[0] = (8000, 6000, 9400)
            valid = gs.copy()
            if j == 8 and len(p.arms) > 2:
                valid[p.arms[1]] = False
            record = pilot.Block(j, p.arms, times, valid)
            group.append(record)
            one = deadlines.Panel(scaled, [record], gs)
            slack = a.independent(p, record, area=area)
            assert len(slack) == len(a.conditions(rule))
            for (arm, mask, hit), endpoint in zip(a.conditions(rule), slack, strict=True):
                check = one.hits if hit else one.misses
                if endpoint >= 0:
                    assert check(arm, mask, endpoint) == 1
                if endpoint < 2000:
                    assert check(arm, mask, endpoint + 1) == 0
        stats, joint = a.scores(p, group, gs, {r.token: area for r in group})
        assert stats["joint"] == sorted(joint)[len(group) // 2]
        assert stats["joint"] <= stats["separate"]
        panel = deadlines.Panel(scaled, group, gs)
        for r in (0, 1, 500, 2000):
            assert (stats["valid"] and stats["separate"] >= r) == panel.complete(10, r)


def test_separate_majorities_and_guard():
    p = plan()
    gs = dict.fromkeys(p.arms, True)
    good = (400, 600)
    blocks = [row(0), row(1, times={1: good}), row(2, times={2: good})]
    stats, values = a.scores(p, blocks, gs)
    assert values == [500, -1, -1]
    assert stats == {"n": 3, "joint": -1, "separate": 500, "k0": 2, "valid": True}
    assert not a.scores(p, [None], gs)[0]["valid"]
    gs[3] = False
    assert not a.scores(p, blocks, gs)[0]["valid"]
    for b in ([row(-1)], [row(1), row(1)]):
        with pytest.raises(ValueError, match="ticket"):
            a.scores(p, b, gs)
    with pytest.raises(ValueError):
        a.conditions(deadlines.Rule(4, 6))


def test_confirm_and_replay_held_both_ways():
    p = plan()
    gs = dict.fromkeys(p.arms, True)
    rows = [row(i, bit=i % 2) for i in range(13)]
    flips = [order_rule.Orientation(p.arms, i % 2) for i in range(13)]
    held = tuple([row(i, bit=b) for i in range(20, 40)] for b in [0, 1])
    source = {"issued": True, "opposite": True, "held": True}

    def replay():
        return a.inspect(p, 9, rows, gs, flips, {"held": (held, None)}, source)

    rec = replay()
    assert rec["radii"]["adaptive"] == 500 and rec["level"] == 2
    rec["id"] = "r"
    total = a.summarize([rec, {"id": "no-alarm"}], ["held"])
    assert total["cases"] == 2 and total["issued"] == 1
    assert total["methods"]["adaptive"]["held"]["positive"] == 1
    held[1][4] = row(24, bit=0)
    with pytest.raises(ValueError, match="reversal"):
        replay()
    held[1][4] = row(24, bit=1)
    source["issued"] = False
    with pytest.raises(ValueError, match="nominal"):
        replay()


def test_alternatives_keep_or_replace_the_nominal_criteria():
    # Extra allowance really changes a fixed question in the early band.
    assert a.menus(8, 4) == {"union": None, "fixed5": 13, "naive": 11}
    assert a.extra_cutoffs(8, 4)["full_fixed"] == 12
    case = {"B": 4, "t": 8, "level": 0, "votes": [502] * 11 + [-1] * 2, "valid": True}
    assert a.extras(case)["endpoints"] == {
        "full_union": -1,
        "full_fixed": -1,
        "only_five": 500,
        "joint_grid": 0,
    }
    assert set(a.extras(dict(case, valid=False))["endpoints"].values()) == {-1}
    for t in (8, 16, 19, 24):
        for b in (1, 3, 4):
            d = serial.design(t, b)
            for name, num in {"union": 2000, "fixed5": 1}.items():
                k = a.menus(t, b)[name]
                if k:
                    assert order_game.single(d.n, k) * num <= a.spare(t, b)
                assert order_game.single(d.n, k - 1 if k else d.n) * num > a.spare(t, b)
