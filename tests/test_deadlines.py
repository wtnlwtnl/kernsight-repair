"""Check pilot compression, both types of witnesses and independent mask enumeration."""

from itertools import combinations_with_replacement
from random import Random

import pytest

from kernsight import deadlines as dd
from kernsight import grades, minimal, pilot, ranges
from scripts.deadline_reference import Reference

LIMITS = minimal.Target((30, 30.0, 30), (0, 2))
RANK = (0, 2, 1)
GUARD = {1: True, 4: True, 5: True}


def job(i, a=(10, 10, 60), c=(120, 10, 10), ac=(10, 10, 10), invalid=0):
    corr = {m: (120, 10, 80) for m in range(7)}
    corr.update({1: a, 4: c, 5: ac})
    return pilot.Block(i, tuple(corr), corr, {m: m != invalid or not m for m in corr})


def picked(**kwargs):
    return dd.plan([job(i, **kwargs) for i in range(3)], LIMITS, RANK)


def test_a_single_accountable_gate():
    fixed = picked()
    assert fixed.rule.cases == ((3, 1),)
    assert fixed.rule.single_gate == 4
    assert fixed.cost == 73 and fixed.design == grades.Design(13, 10)
    rows = [job(i) for i in range(3, 16)]
    report = fixed.confirm(rows, GUARD)
    # 80 <= (1.5 - 0.1666) * 60, but 80 > (1.5 - 0.1667) * 60.
    assert report.level == 1667
    assert [report.recommend(i) for i in range(8)] == [1] * 4 + [5] * 4
    assert report.recommend(2, 1666) == 1 and not report.recommend(2, 1667)
    panel = dd.Panel(fixed, rows, GUARD)
    assert panel.level(10, constant=True) == 0
    assert panel.hits(1, 3, 1666) == 13 and panel.hits(1, 3, 1667) == 0
    assert panel.misses(1, 3) == 0 and panel.misses(1, 4) == 13
    ref = Reference(fixed, rows, GUARD)
    ref.verify(panel, 10, report.level)
    assert ref.audit(1666) == {"supported": 8}


def test_prediction_failure_does_not_withdraw_anchor():
    fixed = picked()
    # In fresh data singleton A can also fall short on B.
    rows = [job(i, a=(10, 33, 43)) for i in range(3, 16)]
    assert Reference(fixed, rows, GUARD).check(10, endpoints=True)
    report = fixed.confirm(rows, GUARD)
    assert report.level == 0
    assert report.recommend(7) == 5 and report.recommend(0) == 0
    assert report.recommend(7, 1) == 0
    assert not report.recommend(3)
    with pytest.raises(ValueError):
        report.recommend(8)
    with pytest.raises(ValueError):
        report.recommend(7, -1)


def test_output_veto_is_specific_to_the_claim():
    fixed = picked()
    rows = [job(i) for i in range(3, 16)]
    assert fixed.confirm(rows, GUARD | {1: False}).level == 0
    assert fixed.confirm(rows, GUARD | {5: False}).level < 0
    assert fixed.confirm(rows, GUARD | {4: False}).level > 0
    assert fixed.confirm([job(33, invalid=1), *rows[1:]], GUARD).level == 0
    assert fixed.confirm([job(33, invalid=5), *rows[1:]], GUARD).level < 0
    # An invalid subset is never evidence for a miss.
    lost = [job(33 + i, invalid=4) for i in range(4)]
    assert fixed.confirm([*lost, *rows[4:]], GUARD).level == -1


def test_incomparable_labels_and_subset_priority():
    fixed = picked(a=(10, 10, 60), c=(40, 10, 10))
    assert fixed.rule.cases == ((3, 1), (6, 4))
    assert fixed.rule.lookup(2) == 1 and fixed.rule.lookup(6) == 4
    assert fixed.rule.lookup(5) == 5 and not fixed.rule.single_gate
    # C can cover A's entire domain and more. The redundant label is removed.
    assert picked(a=(10, 39, 37), c=(10, 10, 40)).rule.cases == ((3, 4),)
    assert picked(a=(10, 10, 40), c=(10, 10, 40)).rule.cases == ((3, 1),)
    # Never take a post-pilot action on a failed screen.
    assert picked(ac=(115, 10, 10)) is None
    assert picked(invalid=5) is None


def test_early_termination_and_bad_masks_rejected():
    fixed = picked()
    fresh = [job(i) for i in range(3, 16)]
    for wrong in (fresh[:-1], [*fresh[1:], fresh[1]], [job(0), *fresh[1:]]):
        with pytest.raises(ValueError):
            fixed.confirm(wrong, GUARD)
    with pytest.raises(ValueError):
        fixed.confirm(fresh, {5: True})
    with pytest.raises(ValueError):
        fixed.confirm([fresh[0].restrict([0, 5]), *fresh[1:]], GUARD)
    for cases in (((7, 1),), ((1, 1), (2, 2)), ((2, 1), (6, 4)), ((1, 4), (1, 1))):
        with pytest.raises(ValueError):
            dd.Rule(3, 5, cases)
    with pytest.raises(ValueError):
        dd.plan(fresh[:3], minimal.Target((1, 1, 1), (0, 1), local=False), RANK)


def test_explicit_dual_for_every_two_stage_outcome():
    for records in combinations_with_replacement(range(-1, 4), 4):
        for included in range(16):
            covers = tuple(x for x in range(4) if included >> x & 1)
            for k in range(1, 5):
                failures = {
                    j
                    for j in range(4)
                    if not any((j | d) == d for d in covers)
                    and sum(r >= 0 and (r | j) == r for r in records) >= k
                }
                witness = dd.uncovered(records, covers, k)
                assert witness in failures if failures else witness is None


def test_wide_jobs_do_not_expand_deadline_masks():
    # 2**1000 sets of deadlines, yet at most six labels.
    full = (1 << 1000) - 1
    labels = tuple(full ^ (1 << i) for i in range(6))
    assert dd.uncovered([full] * 3 + list(labels) * 3, labels, 4) is None
    assert dd.uncovered([full] * 3 + [63], labels, 4) == 63
    assert dd.uncovered([64, 32], (), 2) == 0
    assert dd.uncovered([-1, -1, 0], (), 2) is None


def test_strict_relative_and_inclusive_caps():
    p = picked()
    # 168 is exactly 80% of 210, so this must fail. Use larger thresholds.
    lim = minimal.Target((150.0, 50, 50), (0, 2))
    tab = [job(i, a=(100, 18, 50), c=(120, 18, 50)) for i in range(16)]
    fixed = dd.plan(tab[:3], lim, RANK)
    observed = dd.Panel(fixed, tab[3:], GUARD)
    assert observed.hits(1, 7) == 0 and observed.misses(1, 7) == 13
    assert observed.misses(1, 7, 1) == 0
    eq = dd.Panel(p, [job(i, a=(30, 30, 30)) for i in range(3, 16)], GUARD)
    assert eq.hits(1, 7) == 13 and not eq.hits(1, 7, 1)


def test_against_independent_integer_arithmetic_and_enumeration():
    gen = Random(28382)
    for _ in range(130):
        d = gen.randint(2, 6)
        limit = tuple(gen.choice([19.9, 20, 25.5, 28.9]) for _ in range(d))
        rank = tuple(gen.sample(range(d), 2))
        goal = minimal.Target(limit, rank)
        a, b = (1 << i for i in rank)
        rows = []
        base = tuple(gen.randint(10, 32) for _ in range(d))
        for i in range(19):

            def sample(base=base):
                return tuple(t + gen.randint(-6, 7) for t in base)

            rec = {0: (100,) * d, a: sample(), b: sample()[::-1], a | b: (7,) * d}
            valid = {0: True, a: gen.random() > 0.025, b: gen.random() > 0.025, a | b: True}
            rows.append(pilot.Block(i, tuple(rec), rec, valid))
        p = dd.plan(rows[:3], goal, rank)
        if p is None:
            assert any(not r.valid[m] for r in rows[:3] for m in (a, b))
            continue
        assert p.design == grades.Design(16, 12)
        guard = dict.fromkeys((a, b, a | b), True)
        fast = dd.Panel(p, rows[3:], guard)
        slow = Reference(p, rows[3:], guard)
        for k in (9, 12, 16, 17):
            for constant in (False, True):
                slow.verify(fast, k, fast.level(k, constant=constant), constant=constant)
            geo = ranges.Geometry.from_target(goal)
            assert fast.level(k, constant=True) == ranges.dense(geo, p.rule.default, rows[3:], k)
        for j in slow.masks:
            if p.rule.default != (a | b):
                assert not p.rule.cases and p.rule.lookup(j) == p.rule.default
            else:
                # A covered mask must have a pilot witness and vice versa.
                possible = {
                    m
                    for m in (a, b)
                    if all(z.valid[m] for z in rows[:3])
                    and sum(
                        sum(z.elapsed[m]) <= sum(limit)
                        and all(t <= limit[h] for h, t in enumerate(z.elapsed[m]) if j & (1 << h))
                        for z in rows[:3]
                    )
                    >= 2
                }
                assert (p.rule.lookup(j) in possible) if possible else (p.rule.lookup(j) == a | b)
