"""Compare compressed partial decisions with independent exhaustive checks."""

from random import Random

import pytest

from kernsight import deadlines as dd
from kernsight import grades, pilot
from kernsight.waivers import Budget, _uncovered
from scripts.deadline_reference import Reference


def block(i, mask=1, width=3, invalid=0):
    elapsed = {
        0: (150,) * width,
        3: (20,) * width,
        2: (131,) * width,
        1: tuple(10 if mask & (1 << j) else 46 for j in range(width)),
    }
    return pilot.Block(i, tuple(elapsed), elapsed, {a: not a or a != invalid for a in elapsed})


def order(labels=(), width=3):
    return dd.Plan(
        dd.Rule(width, 3, labels),
        (45,) * width,
        frozenset((-3, -2, -1)),
        21,
        grades.Design(13, 10),
    )


CLEAN = {1: True, 2: True, 3: True}


def test_two_waivers_required_for_first_gap():
    # The first singleton hits iff no more than stage 0 is protected.
    plan = order()
    rows = [block(i) for i in range(13)]
    report = Budget.unit(plan).confirm(rows, CLEAN)
    assert plan.confirm(rows, CLEAN).level == 0
    assert report.allowance == 1
    assert report.limiting.protected == 1
    assert report.limiting.edit == 1 and report.limiting.condition == "misses"
    assert [report.recommend(j) for j in range(8)] == [0, 0, 0, 3, 0, 3, 3, 3]
    assert report.recommend(7, 1) == 0
    weighted = Budget(plan, (1, 9, 3)).confirm(rows, CLEAN)
    assert weighted.allowance == 11
    assert weighted.recommend(2) == weighted.recommend(4) == 3
    assert weighted.recommend(1) == 0


def test_veto_only_matters_when_recommendation_is_reachable():
    plan = order(((1, 1),))
    rows = [block(i) for i in range(13)]
    request = Budget.unit(plan)
    veto = request.confirm(rows, CLEAN | {1: False})
    assert veto.allowance == 1 and veto.limiting.condition == "output"
    assert request.confirm(rows, CLEAN | {3: False}).allowance == -1
    result = request.confirm(rows, CLEAN)
    assert result.complete and result.allowance == 3 and result.recommend(0) == 1
    assert result.radius_bp == plan.confirm(rows, CLEAN).level - 1
    assert result.recommend(3, result.radius_bp + 1) == 0
    with pytest.raises(ValueError):
        request.confirm(rows[:-1], CLEAN)
    with pytest.raises(ValueError):
        request.confirm(rows[:-1] + [block(-1)], CLEAN)
    with pytest.raises(ValueError):
        result.recommend(8)
    with pytest.raises(ValueError):
        result.recommend(1, -1)
    for w in ((), [1, 2, 3], (1, 0, 3), (True, 1, 3), (1, 1.0, 1)):
        with pytest.raises(ValueError):
            Budget(plan, w)


def test_failure_of_hit_and_miss_checks():
    plan = order(((3, 1),))
    r = Budget.unit(plan).confirm([block(i) for i in range(13)], CLEAN)
    assert r.allowance == 0 and r.limiting.condition == "hits"
    # Four invalid observations for a nonrecommended subset leave at most nine misses.
    r = Budget.unit(order()).confirm(
        [block(i, invalid=2 if i < 4 else 0) for i in range(13)], CLEAN
    )
    assert r.allowance == -1 and r.limiting.condition == "misses"


def test_nonnegative_masks_only_and_high_dimension():
    assert not list(_uncovered([-1, 0, 0], (), 3))
    assert list(_uncovered([0, 0], (), 2)) == [0]
    assert not list(_uncovered([0, 0], (0,), 2))
    with pytest.raises(ValueError):
        list(_uncovered([], (), 0))
    m = (1 << 500) - 1
    many = Budget.unit(order(width=500)).confirm([block(i, m ^ 9, 500) for i in range(13)], CLEAN)
    assert many.allowance == 1 and many.limiting.protected == m ^ 9


def test_random_multiplicities_and_unordered_weights():
    rng = Random(18301)
    for _ in range(600):
        width = rng.randrange(2, 9)
        anchors = list(range(2**width - 1))
        rng.shuffle(anchors)
        labels = []
        for x in anchors[: rng.randrange(7)]:
            if all(x & m not in (x, m) for m, _ in labels):
                labels.append((x, rng.choice((1, 2))))
        plan = order(tuple(labels), width)
        order_ = Budget(plan, tuple(rng.randrange(1, 10) for _ in range(width)))
        rows = [
            block(i, rng.choice(anchors), width, rng.choice([0] * 18 + [1, 2])) for i in range(13)
        ]
        guards = {a: bool(rng.randrange(10)) for a in CLEAN}
        k = rng.randrange(1, 14)
        ref = Reference(plan, rows, guards)
        failed = [
            j
            for j in ref.masks
            if not ref.clean[ref.choices[j]] or min(ref.facts(ref.choices[j], j, 0)) < k
        ]
        gap = order_.first_gap(dd.Panel(plan, rows, guards), k)
        if failed:
            assert gap.protected in failed
            assert gap.cost == min(map(order_.cost, failed))
        else:
            assert gap is None
