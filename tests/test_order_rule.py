from dataclasses import replace
from itertools import combinations, product

import pytest

from kernsight import deadlines, grades, pilot
from kernsight import order_rule as rule


def setting(n=13, hits=13):
    action = 5 if n == 13 else 1
    r = deadlines.Rule(3, action, ((3, 1),) if n == 13 else ())
    plan = deadlines.Plan(
        r, (30, 30, 30), frozenset(range(3)), 21, grades.Design(n, 10 if n == 13 else 18)
    )
    entries = [rule.Orientation(plan.arms, i % 2) for i in range(n)]
    rows = []
    for i, e in enumerate(entries):
        slow = (120, 10, 80)
        elapsed = {0: slow, 1: (10, 10, 60), 4: slow}
        elapsed[action] = (10, 10, 10) if i < hits else slow
        rows.append(
            pilot.Block(
                i + 3, e.order, {a: elapsed[a] for a in e.order}, dict.fromkeys(e.order, True)
            )
        )
    return plan, rows, dict.fromkeys(plan.arms, True), entries


@pytest.mark.parametrize(
    "n,hits,level",
    [
        (13, 10, 0),
        (13, 11, 1),
        (13, 12, 1),
        (13, 13, 2),
        (26, 18, 0),
        (26, 19, 1),
        (26, 21, 1),
        (26, 22, 2),
    ],
)
def test_specific_report(n, hits, level):
    case = rule.confirm(*setting(n, hits))
    assert case.level == level
    assert case.votes[0] == hits
    assert case.design.columns == (4 if n == 13 else 1)
    assert case.recommend(0) == int(level >= 1)
    assert case.recommend(0, opposite=True) == int(level == 2)
    assert case.recommend(7, opposite=True) == (case.rule.default if level == 2 else 0)


def test_masks_and_forces():
    # Exhaust every reachable exception antichain for one representative pair.
    shapes = set()
    for size in range(4):
        for masks in combinations(range(7), size):
            if any(a & b in (a, b) for a, b in combinations(masks, 2)):
                continue
            for chosen in product((1, 4), repeat=size):
                r = deadlines.Rule(3, 5, tuple(zip(masks, chosen, strict=True)))
                cols = rule.columns(r)
                assert len(cols) == len(set(cols))
                shapes.add(len(cols))
                for j in range(8):
                    a = r.lookup(j)
                    assert any(
                        c.direction == "hit" and c.arm == a and j & c.mask == j for c in cols
                    )
                    if a == 5:
                        for e in (1, 4):
                            assert any(
                                c.direction == "miss" and c.arm == e and j & c.mask == c.mask
                                for c in cols
                            )
                assert (len(cols) - 1 - len(masks)) % 2 == 0
    assert min(shapes) == 3 and max(shapes) == 10
    with pytest.raises(ValueError):
        rule.columns(deadlines.Rule(2, 1))


def test_precommitted_orientations():
    plan, rows, guards, choices = setting()
    guards[1] = False
    r = rule.confirm(plan, rows, guards, choices)
    assert not r.valid and r.votes[0] == 13 and r.level == 0
    for bad in (choices[:-1], choices[::-1] + choices[:1], choices[1:] + choices[:1]):
        with pytest.raises(ValueError):
            rule.confirm(plan, rows, guards, bad)
    with pytest.raises(ValueError):
        rule.confirm(replace(plan, screening=12), rows, guards, choices)
    with pytest.raises(ValueError):
        rule.confirm(plan, rows[:-1], guards, choices[:-1])
    with pytest.raises(ValueError):
        rule.confirm(plan, rows[:-1] + rows[:1], guards, choices)


@pytest.mark.parametrize(
    "first,bit",
    [
        ((1, 0), 0),
        ((), 1),
        ((0, 1, 1), 1),
        ((0, False), 0),
        ((0, 1), True),
        ((0, 1), 2),
        ((0, -1), 0),
    ],
)
def test_bad_template(first, bit):
    with pytest.raises(ValueError):
        rule.Orientation(first, bit)
