"""Check the adaptive trial against complete matched panels, including late vetoes."""

from collections import Counter
from random import Random

import pytest

from kernsight import deadlines as dd
from kernsight import grades, minimal, pilot
from kernsight.deadline_trial import Trial


def row(i, left=(10, 10, 60), right=(60, 10, 10), both=(10, 10, 10), invalid=-1):
    times = dict.fromkeys(range(7), (120, 10, 80))
    times.update({1: left, 4: right, 5: both})
    return pilot.Block(i, tuple(times), times, {a: a != invalid for a in times})


def basic(**kwargs):
    return dd.plan(
        [row(i, **kwargs) for i in range(3)], minimal.Target((30, 30, 30), (0, 2)), (0, 2, 1)
    )


def run(plan, rows, anchor=False):
    trial = Trial(plan, anchor_only=anchor)
    for r in rows:
        if not trial.needed:
            break
        trial.add(r.restrict(trial.needed))
    return trial


def test_six_calls_are_necessary_for_a_pair_with_two_alternatives():
    plan = basic()
    rows = [row(i) for i in range(3, 16)]
    full = run(plan, rows)
    point = run(plan, rows, True)
    assert plan.rule.outputs == {1, 4, 5}
    assert full.result().level >= 1 and point.result().level == 0
    assert full.cost == 73 and point.cost == 67
    for bad in (1, 4):
        late = rows[:-1] + [row(15, invalid=bad)]
        assert run(plan, late).result().level == 0
    assert full.result({1: True, 4: False, 5: True}).level == 0
    with pytest.raises(ValueError, match="behavior"):
        full.result({5: True})


def test_avoid_unneeded_arms_but_keep_veto():
    plan = basic(right=(120, 10, 10))
    assert plan.rule.outputs == {1, 5}
    rows = [row(i, right=(120, 10, 10)) for i in range(3, 16)]
    trial = run(plan, rows)
    assert len(trial.observed[4]) == 10
    assert len(trial.observed[1]) == 13
    assert trial.cost == 70
    assert trial.result().level >= 1
    assert run(plan, rows[:-1] + [row(15, invalid=5)]).result().level < 0
    assert run(plan, rows[:2] + [row(5, invalid=5)]).cost == 33


def test_bad_records():
    plan = basic()
    t = Trial(plan)
    with pytest.raises(ValueError, match="still required"):
        t.result()
    for bad in (row(3), row(0).restrict(t.needed), row(3).restrict([0, 1, 5])):
        with pytest.raises(ValueError, match="Wrong"):
            t.add(bad)
    assert t.cost == 21
    t.add(row(3).restrict(t.needed))
    with pytest.raises(ValueError, match="Wrong"):
        t.add(row(3).restrict(t.needed))


def test_cross_check_degenerate_and_high_dimensional_jobs():
    rng = Random(171)
    for width in (2, 3, 6, 16, 67):
        full = (1 << width) - 1
        for case in range(75):
            labels = list(dict.fromkeys(rng.randrange(full) for _ in range(3)))
            keep = [d for d in labels if not any(d != o and d & o == d for o in labels)]
            choices = tuple((m, rng.choice([1, 2])) for m in keep) if case % 3 else ()
            s = 1 if case % 6 == 0 else 3
            plan = dd.Plan(
                dd.Rule(width, s, choices),
                (100,) * width,
                frozenset(range(3)),
                21,
                grades.best(13 if s == 3 else 26),
            )
            rows = []
            for t in range(3, 3 + plan.design.n):
                times = {0: (180,) * width}
                valid = {0: True}
                for a in plan.arms[1:]:
                    valid[a] = rng.random() >= 0.02
                    if a == s and rng.random() < 0.88:
                        times[a] = tuple(rng.randint(45, 100) for _ in range(width))
                    elif rng.random() < 0.7:
                        sample = next((d for d, b in choices if b == a), 0)
                        times[a] = tuple(30 if (sample & (1 << j)) else 115 for j in range(width))
                    else:
                        times[a] = tuple(rng.randint(42, 121) for _ in range(width))
                rows.append(pilot.Block(t, tuple(times), times, valid))
            flags = {a: rng.random() >= 0.04 for a in plan.arms}
            full_trial = run(plan, rows)
            exact = plan.confirm(rows, flags)
            point = run(plan, rows, True)
            assert full_trial.result(flags).level == exact.level
            assert point.result(flags).level == min(exact.level, 0)
            assert full_trial.tokens == point.tokens
            assert (
                0
                <= full_trial.cost - point.cost
                <= (len(plan.arms) - 2) * (plan.design.n - plan.design.k)
            )


def test_stricter_backup_and_sharp_failure_law():
    from math import comb

    from kernsight import backup

    assert backup.cutoff(16, 12) == 13
    assert backup.cutoff(13, 10) == 12
    plan = basic(right=(120, 10, 80))
    support = Counter()
    for hits in range(14):
        rows = [
            row(i + 3, left=(10, 10, 60) if i < hits else (120, 10, 80), right=(120, 10, 80))
            for i in range(13)
        ]
        guards = {a: True for a in plan.arms}
        primary = plan.confirm(rows, guards)
        out = backup.decide(plan, rows, guards)
        assert primary.level >= 0 and out.report.level >= primary.level
        assert out.secondary == (hits <= 1)
        assert bool(out.report.rule.cases) == (hits > 1)
        if out.report.level >= 1:
            support["all"] += comb(13, hits)
        if primary.level >= 1:
            support["primary"] += comb(13, hits)
    assert support == {"primary": 378, "all": 392}
    assert 20 * support["all"] < 2**13 < 20 * (support["primary"] + 92)


def test_secondary_uses_original_anchor_and_respects_external_tests():
    from kernsight import backup

    plan = basic(right=(120, 10, 80))
    rows = [
        row(
            i,
            left=(120, 10, 80),
            right=(120, 10, 80),
            both=(10, 10, 10) if i < 13 else (120, 10, 80),
        )
        for i in range(3, 16)
    ]
    # Ten hits validate the primary anchor. Both simple alternatives are slow.
    result = backup.decide(plan, rows, {5: True})
    assert result.secondary and result.report.level == 1
    assert result.report.recommend(0) == 5
    assert backup.decide(plan, rows, {5: False}).report.level == -1
    rows = [row(i, right=(120, 10, 80)) for i in range(3, 16)]
    vetoed = backup.decide(plan, rows, {5: True, 1: False})
    assert not vetoed.secondary and vetoed.report.level == 0
    with pytest.raises(ValueError, match="checks"):
        backup.decide(plan, rows, {5: True})
    with pytest.raises(ValueError, match="Incomplete"):
        backup.decide(plan, rows[:-1], {})
    with pytest.raises(ValueError, match="exceeds"):
        backup.cutoff(13, 6)
