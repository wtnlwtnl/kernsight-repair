import random
from itertools import combinations, product

import pytest

from kernsight import pilot as p
from kernsight.minimal import Target

CONTRACT = Target((100, 100, 100), (0, 1), local=False)


def trial(i, success=(3,), invalid=(), n=3):
    arms = tuple(range(1 << n))
    values = {m: (30,) * n if m in success else (140,) * n for m in arms}
    return p.Block(i, arms, values, {m: m not in invalid for m in arms})


def test_prioritized_family_and_every_subset():
    assert p.family((1, 0, 2)) == (2, 1, 4, 3, 6, 5)
    for k in range(1, 9):
        for j in range(k):
            family = p.family(list(range(k)), j + 1)
            for mask in family:
                closure = set(p.subsets(mask))
                assert closure == {s for s in family if mask & s == s}
                assert len(closure) == 2 ** mask.bit_count() - 1
    with pytest.raises(ValueError):
        p.family((1, 1))


def test_strict_deletion_is_insufficient_for_nonmonotone_sets():
    # ABC and A pass. None of AB, AC and BC pass.
    b = trial(0, success=(1, 7))
    assert b.witness(7, CONTRACT, "pass") == (True,)
    assert b.witness(7, CONTRACT, "joint") == (False,)
    assert sum(b.witness(7, CONTRACT, "separate")) == 6
    assert not trial(1, success=(3,), invalid=(2,)).witness(3, CONTRACT, "joint")[0]
    with pytest.raises(ValueError):
        b.restrict([0, 1, 7]).witness(7, CONTRACT, "joint")


def test_inference_cutoff_and_retry_forbidden():
    assert p.tail(13) == 378 / 8192 and p.tail(10) == 11 / 1024
    stages = [trial(i) for i in range(3)]
    nominee = p.nominate(stages, CONTRACT, (1, 0, 2))
    assert nominee.mask == 3 and nominee.executions == 21
    t = p.Confirmation(nominee)
    with pytest.raises(ValueError):
        t.add(stages[0])
    for j in range(3, 15):
        t.add(trial(j))
    assert t.status == "pending"
    t.add(trial(15, invalid=(3,)))
    assert t.status == "reject" and t.executions == 73
    with pytest.raises(ValueError):
        t.add(trial(16))
    with pytest.raises(ValueError):
        p.finish(nominee, [trial(3)])


def test_audit_exact_size_over_all_sequences_at_half():
    nominee = p.nominate([trial(i) for i in range(3)], CONTRACT, (1, 0, 2))
    possible = {(i, hit): trial(i, (3,) if hit else (1, 3)) for i in range(3, 16) for hit in (0, 1)}
    for n, k in ((10, 9), (13, 10)):
        retained = 0
        for outcomes in product((0, 1), repeat=n):
            t = p.Confirmation(nominee, n)
            for i, hit in enumerate(outcomes, start=3):
                t.add(possible[i, hit])
                if t.status != "pending":
                    break
            assert (t.status == "confirmed") == (sum(outcomes) >= k)
            retained += t.status == "confirmed"
        assert retained / 2**n == p.tail(n)


def test_pilot_and_futility_agree_with_independent_dense_oracle():
    rng = random.Random(913)
    order = (2, 0, 1)
    for _ in range(350):
        truth = []
        invalid = []
        blocks = []
        for i in range(16):
            good = {k for k in range(1, 8) if rng.random() < 0.25}
            bad = {k for k in range(1, 8) if rng.random() < 0.02}
            truth.append(good)
            invalid.append(bad)
            blocks.append(trial(i, good, bad))

        def passes(item, where, need, invalid=invalid, truth=truth):
            if any(item in invalid[i] for i in where):
                return False
            sub = {k for k in range(1, 8) if k != item and k & item == k}
            return (
                sum(item in truth[i] and sub.isdisjoint(invalid[i] | truth[i]) for i in where)
                >= need
            )

        dense = [sum(1 << k for k in s) for w in (1, 2, 3) for s in combinations(order, w)]
        pick = next((m for m in dense if passes(m, range(3), 2)), 0)
        got = p.nominate(blocks[:3], CONTRACT, order, width=3)
        assert got.mask == pick
        keep = pick if pick and passes(pick, range(3, 16), 10) else 0
        answer = p.finish(got, blocks[3:])
        assert answer.confirmed == keep
        assert answer.executions <= answer.complete_cost <= 128


def test_separate_and_pass_baselines_use_their_own_contrasts():
    pilot = [trial(j) for j in range(3)]
    # Different smaller alternatives work on different requests.
    fresh = [trial(i, (1, 3) if i < 6 else (2, 3) if i < 9 else (3,)) for i in range(3, 16)]
    results = {
        rule: p.finish(p.nominate(pilot, CONTRACT, (0, 1, 2), rule=rule), fresh) for rule in p.RULES
    }
    assert results["joint"] == p.Decision(3, 0, 37, 73)
    assert results["separate"] == p.Decision(3, 3, 73, 73)
    assert results["pass"] == p.Decision(3, 3, 47, 47)
    assert not p.nominate([trial(i, ()) for i in range(3)], CONTRACT, (0, 1)).mask
