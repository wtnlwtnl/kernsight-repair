from importlib import import_module
from pathlib import Path
from random import Random

import pytest

from kernsight import deadlines as dd
from kernsight import minimal
from kernsight import necessity as ns
from kernsight.pilot import Block, subsets


@pytest.fixture
def census(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("pivotal_study")


def test_boundary_and_unequal_votes():
    assert ns.per_alternative(13, 10, 10) == 1
    assert ns.per_alternative(3, 2, 2) == 2
    assert ns.per_alternative(20, 11, 11) == 5
    assert ns.per_alternative(9, 3, 7) == 7
    assert ns.per_alternative(9, 7, 3) == 3
    for invalid in [(10, 4, 6), (7, 8, 7), (1, True, 1), (0, 0, 0)]:
        with pytest.raises(ValueError):
            ns.per_alternative(*invalid)


def test_equality_is_constructive(census):
    for s in (1, 2, 3):
        row = census.equality(s, 13, 10, 10)
        assert row["required"] == 2**s - 2
    assert census.equality(3, 3, 2, 2)["required"] == 12
    assert census.profiles(3, 2)["symbols"] == 36


def test_without_complete_answer_the_size_bound_does_not_apply():
    d = 10
    full = (1 << d) - 1
    policy = ns.Policy(d, 3, tuple((full ^ (1 << j), 1) for j in range(d)))
    late = tuple(m for m, _ in policy.labels) + (full,) * 3
    table = {
        1: ns.Votes(d, late, late, True),
        2: ns.Votes(d, (-1,) * 13, (-1,) * 13, True),
        3: ns.Votes(d, (full,) * 13, (full,) * 13, True),
    }
    guard = dict.fromkeys(table, True)
    assert ns.violation(policy, table, 10, 10, guard, anchor_only=True) is None
    assert ns.violation(policy, table, 10, 10, guard).reason == "hits"
    assert policy.forces() == (full,)
    with pytest.raises(ValueError, match="pivotal"):
        ns.pivotal(policy, table, 10, 10, full)


def test_invalid_arm_never_proves_a_miss():
    policy = ns.Policy(2, 3, ())
    rows = [
        Block(
            i,
            (0, 1, 2, 3),
            {0: (300, 300), 1: (300, 300), 2: (300, 300), 3: (20, 20)},
            {0: True, 1: i == 0, 2: True, 3: True},
        )
        for i in range(3)
    ]
    target = minimal.Target((150, 150), (0, 1))
    table = {a: ns.votes(rows, target, a) for a in range(1, 4)}
    fail = ns.violation(policy, table, 2, 2, dict.fromkeys(table, True))
    assert fail.reason == "misses" and fail.obligation == 1
    with pytest.raises(ValueError, match="Repeated"):
        ns.votes([rows[1], rows[1]], target, 1)


def check_assignment(rule, table, h, m, guards, j):
    action = rule.choose(j)
    current = table[action]
    return (
        guards[action]
        and current.valid
        and len(current.hit_rows(j)) >= h
        and all(len(table[b].miss_rows(j)) >= m for b in subsets(action) if b != action)
    )


def test_arbitrary_priorities_restrictions_and_numerical_corners():
    rng = Random(442)
    for _ in range(650):
        d = rng.randint(1, 6)
        full = (1 << d) - 1
        labels = []
        for j in rng.sample(range(full), min(full, rng.randrange(10))):
            if not any(j | k == k for k, a in labels):
                labels.append((j, rng.randint(1, 6)))
        rule = ns.Policy(d, 7, tuple(labels))
        n = rng.randint(1, 7)
        h = rng.randint(1, n)
        m = rng.randint(n - h + 1, n)
        table = {}
        for a in range(1, 8):
            easy = tuple(rng.randint(-1, full) for _ in range(n))
            hard = tuple(x & rng.randint(0, full) if x >= 0 else -1 for x in easy)
            table[a] = ns.Votes(d, hard, easy, rng.random() < 0.93)
        guard = {a: rng.random() < 0.95 for a in table}
        bad = ns.violation(rule, table, h, m, guard)
        invalid = {j for j in range(full + 1) if not check_assignment(rule, table, h, m, guard, j)}
        assert (bad is None) == (not invalid)
        if bad:
            assert bad.mask in invalid and rule.choose(bad.mask) == bad.action
        forces = {j for j in range(full + 1) if rule.choose(j) == 7}
        expected = {j for j in forces if all(j ^ bit not in forces for bit in ns.bits(j))}
        assert set(rule.forces()) == expected
        assert rule.explain(full) in expected


def test_skip_earlier_incomparable_action():
    # A takes all subsets of {1}. BC takes the remaining subsets of {1,2}.
    rule = ns.Policy(3, 7, ((1, 1), (3, 6)))
    masks = {1: 1, 2: 1, 3: -1, 4: -1, 5: -1, 6: 3, 7: 7}
    table = {a: ns.Votes(3, (j,) * 3, (j,) * 3, True) for a, j in masks.items()}
    guards = dict.fromkeys(masks, True)
    assert ns.violation(rule, table, 2, 2, guards) is None
    assert rule.forces() == (4,)
    assert rule.explain(1) is None
    # B hitting at {2} disqualifies BC at a choice it really serves.
    table[2] = ns.Votes(3, (2,) * 3, (2,) * 3, True)
    assert ns.violation(rule, table, 2, 2, guards) == (2, 6, 2, "misses")


def test_first_two_sizes_match_existing_selection():
    rng = Random(273)
    rank = (2, 0, 1)
    target = minimal.Target((150,) * 3, rank[:2])
    seen = set()
    for _ in range(450):
        screen = []
        for i in range(3):
            times = {0: (300,) * 3, 7: (20,) * 3}
            for a in range(1, 7):
                times[a] = tuple(rng.choice((20, 150, 160)) for _ in range(3))
            valid = {a: not a or rng.random() > 0.05 for a in times}
            screen.append(Block(i, tuple(times), times, valid))
        narrow = dd.plan(screen, target, rank)
        wide = ns.fit(screen, target, rank)
        if wide:
            seen.add(wide.default.bit_count())
        if narrow:
            assert all(narrow.rule.lookup(m) == wide.choose(m) for m in range(8))
        else:
            assert wide is None or wide.default == 7
    assert seen == {1, 2, 3}


def test_malformed_policy():
    for labels in [((1, 1), (1, 2)), ((2, 1), (0, 2)), ((3, 4),), ((0, 3),)]:
        with pytest.raises(ValueError):
            ns.Policy(2, 3, labels)
    with pytest.raises(ValueError):
        ns.Votes(3, (3,), (4,), True)
    with pytest.raises(ValueError):
        list(ns.bits(-1))


@pytest.mark.parametrize(("budget", "size", "threshold"), [(80, 5, 5), (128, 13, 10)])
def test_complete_triple_schedule_and_veto(census, budget, size, threshold):
    # Construct all six different repair alternatives, each critical for one deadline.
    _, goal, samples, _ = census.construction(3, 18, 18, 18)
    plan = ns.plan(samples[:3], goal, (2, 1, 0), triple_budget=budget)
    assert plan.design.n == size and plan.design.k == threshold
    assert plan.arms == tuple(range(8))
    guards = dict.fromkeys(range(8), True)
    with pytest.raises(ValueError, match="new requests"):
        plan.confirm(samples[:size], guards)
    fresh = samples[3 : 3 + size]
    full = plan.confirm(fresh, guards)
    assert full.cost == 24 + 8 * size <= budget
    assert full.policy.forces() == (63,)
    assert full.recommend(63) == 7
    assert full.recommend(62) == 1
    guards[1] = False
    result = plan.confirm(fresh, guards)
    assert result.recommend(63) == 7 and result.recommend(62) == 0
    assert result.rule_error.reason == "output"
    guards[7] = False
    assert not plan.confirm(fresh, guards).recommend(63)
