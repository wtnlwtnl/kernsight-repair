import random

import pytest

from kernsight import component_rules as rules
from kernsight import minimal, necessity, pilot


def test_three_edits_two_stages_two_distinct_deadlines():
    # The first and second changes each suffice with one particular deadline.
    t = {
        0: (200, 200),
        1: (40, 190),
        2: (190, 40),
        3: (52, 52),
        4: (180, 200),
        5: (160, 160),
        6: (170, 170),
        7: (47, 47),
    }
    data = [rules.Row(i, t) for i in range(16)]
    plan = rules.plan(data[:3], (150, 150), (0, 1, 2))
    assert plan.policy.default == 3 and plan.policy.labels == ((1, 1), (2, 2))
    assert plan.cost == 76 and (plan.horizon.n, plan.horizon.k) == (13, 10)
    assert plan.edits == (1, 2, 3)
    rest = [rules.Row(i, {k: v for k, v in t.items() if k < 4}) for i in range(3, 16)]
    guards = {1: True, 2: True, 3: True}
    decision = plan.confirm(rest, guards)
    assert [decision.recommend(i) for i in range(4)] == [1, 1, 2, 3]
    guards[1] = False
    rejected = plan.confirm(rest, guards)
    assert rejected.recommend(3) == 3 and rejected.recommend(1) == 0
    with pytest.raises(ValueError, match="fresh"):
        plan.confirm(data[:13], guards)
    with pytest.raises(ValueError, match="fresh"):
        plan.confirm(data[:3], guards)


def test_unsupported_reversal_not_a_miss():
    rows = [rules.Row(i, {0: (100,), 1: None, 2: (90,), 3: (25,)}) for i in range(3)]
    assert not rules.votes(rows, (50,), 1).miss_rows(1)
    assert not rules.votes(rows, (50,), 1).hit_rows(0)
    assert rules.plan(rows, (50,), (1, 0)) is None
    with pytest.raises(ValueError, match="valid installation"):
        rules.Row(2, {0: None})
    with pytest.raises(ValueError, match="Missing"):
        rules.votes(rows, (100,), 4)
    with pytest.raises(ValueError, match="Missing"):
        rules.votes(rows, (100, 100), 1)
    with pytest.raises(ValueError, match="positive"):
        rules.Row(2, {0: (0,)})


def test_anchor_bounds_and_budget():
    for edits, expected in ((1, (26, 18)), (2, (16, 12)), (3, (5, 5))):
        full = (1 << edits) - 1
        source = {a: (80,) for a in range(full)}
        source.update({0: (100,), full: (79,)})
        rows = [rules.Row(i, source) for i in range(3)]
        plan = rules.plan(rows, (80,), list(range(edits)))
        assert (plan.horizon.n, plan.horizon.k) == expected
        assert plan.cost <= 80 and plan.policy.default == full
        assert set(rules.votes(rows, (79,), full).hit_rows(1)) == {0, 1, 2}
    with pytest.raises(ValueError):
        rules.plan(rows, (80,), (1,))


def test_randomized_agreement_with_complete_pilot():
    rng = random.Random(261220)
    limits = (160, 150, 140)
    target = minimal.Target(limits, (0, 1))
    returned = 0
    for _ in range(90):
        rows = []
        compatible = []
        order = list(range(3))
        rng.shuffle(order)
        for r in range(3):
            vals = {a: tuple(rng.randint(20, 190) for _ in limits) for a in range(1, 8)}
            vals[0] = (215, 215, 215)
            valid = {a: a == 0 or rng.random() > 0.02 for a in range(8)}
            rows.append(rules.Row(r, {a: v if valid[a] else None for a, v in vals.items()}))
            compatible.append(pilot.Block(r, tuple(range(8)), vals, valid))
        expected = necessity.plan(compatible, target, order)
        actual = rules.plan(rows, limits, order)
        assert (actual is None) == (expected is None)
        if expected:
            returned += 1
            assert expected.policy == actual.policy
            assert expected.cost == actual.cost
        for a in range(1, 8):
            assert rules.votes(rows, limits, a) == necessity.votes(compatible, target, a)
    assert returned > 50
