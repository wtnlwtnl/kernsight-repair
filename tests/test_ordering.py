"""Pilot-only partial choices, including abstentions and failures of a fallback."""

from dataclasses import replace
from random import Random

import pytest

from kernsight import minimal, ordering, pilot
from scripts.deadline_reference import Reference

GOAL = minimal.Target((45, 45, 45), (0, 1))
RANK = (0, 1, 2)
CHECK = dict.fromkeys(range(7), True)


def row(i, a=(8, 12, 61), pair=(25, 26, 14), invalid=None):
    t = dict.fromkeys(range(7), (100, 115, 97))
    t[1] = a
    t[3] = pair
    return pilot.Block(i, tuple(t), t, {k: k != invalid for k in t})


def test_no_retry_when_confirmation_loses_anchor():
    p = ordering.freeze([row(i) for i in range(3)], GOAL, RANK)
    assert not p.fallback and p.first == 7 and p.base.design.n == 13
    rows = [row(i) for i in range(3, 16)]
    good = p.confirm(rows, CHECK)
    assert good.complete and good.recommend(0) == 1 and good.recommend(7) == 3
    assert good.radius_bp == p.base.confirm(rows, CHECK).level - 1
    for j in p.choices:
        assert good.recommend(j, good.radius_bp + 1) == 0
    failed = p.confirm(rows, CHECK | {3: False})
    assert not failed.covered
    late = p.confirm([row(i, pair=(60, 15, 10)) for i in range(3, 16)], CHECK)
    assert not late.covered
    with pytest.raises(ValueError):
        p.confirm(rows[:-1], CHECK)
    with pytest.raises(ValueError):
        p.confirm([row(0), *rows[1:]], CHECK)
    with pytest.raises(ValueError):
        good.recommend(8)
    with pytest.raises(ValueError):
        good.recommend(3, -1)


def test_job_fallback_is_preselected():
    p = ordering.freeze([row(i, pair=(8, 12, 70)) for i in range(3)], GOAL, RANK)
    assert p.fallback and p.first == 0 and p.base.rule.default == 1
    assert p.choices == (0, 1, 2, 3) and p.base.design.n == 26
    rows = [row(i, a=(8, 12, 9)).restrict([0, 1]) for i in range(3, 29)]
    ans = p.confirm(rows, CHECK)
    assert ans.covered == {0, 1, 2, 3}
    # The fallback cannot add a choice based on excellent fresh times.
    assert ans.recommend(7) == ans.recommend(1, 1) == 0
    assert ans.recommend(1) == 1 and not ans.complete
    assert not p.confirm(rows, CHECK | {1: False}).covered
    with pytest.raises(ValueError):
        replace(p, scores=p.scores[:-1])


def test_unqualified_and_ties():
    bad = (70, 70, 70)
    assert ordering.freeze([row(i, bad, bad) for i in range(3)], GOAL, RANK) is None
    with pytest.raises(ValueError):
        ordering.freeze([row(i) for i in range(3)], minimal.Target((45,) * 9, (0, 1)), RANK)
    # A is the job-only fallback, qualified at both other labels equally.
    p = ordering.freeze([row(i, (9, 9, 55), bad) for i in range(3)], GOAL, RANK)
    assert list(p.groups()) == [(0,), (1, 2, 3)]
    rows = [row(i, a=(46, 10, 55)) for i in range(3, 29)]
    assert p.confirm(rows, CHECK).covered == {0}


def test_agreement_with_integer_thresholds():
    rng = Random(271391)
    count = 0
    for test in range(120):

        def random_row(i):
            return row(
                i,
                tuple(rng.randint(1, 65) for _ in range(3)),
                tuple(rng.randint(5, 50) for _ in range(3)),
                rng.choice([None] * 5 + [1, 2]),
            )

        pilot_rows = [random_row(i) for i in range(3)]
        p = ordering.freeze(pilot_rows, GOAL, RANK)
        if p is None:
            continue
        count += 1
        ref = Reference(p.base, pilot_rows, CHECK)
        for j, score in enumerate(p.scores):
            a = ref.choices[j]
            assert score.votes == min(ref.facts(a, j, 0))
            if score.radius_bp >= 0:
                assert min(ref.facts(a, j, score.radius_bp)) >= 2
            if score.radius_bp < 2000:
                assert min(ref.facts(a, j, score.radius_bp + 1)) < 2
        rows = [random_row(i + 4) for i in range(p.base.design.n)]
        check = Reference(p.base, rows, CHECK)
        covered = set()
        for group in p.groups():
            if any(
                not check.clean[check.choices[j]]
                or min(check.facts(check.choices[j], j, 0)) < p.base.design.k
                for j in group
            ):
                break
            covered.update(group)
        assert p.confirm(rows, CHECK).covered == covered
    assert count >= 90
