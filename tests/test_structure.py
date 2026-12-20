"""Independent tests of the strict two-thirds rule using concrete timings and abstract votes."""

from itertools import combinations, combinations_with_replacement, product
from random import Random
from types import SimpleNamespace

import pytest

from kernsight import deadlines as dd
from kernsight import grades, pilot, structure


def votes(rule, left, right, k, *, good=(True, True, True)):
    def read(mask):
        if mask is None:
            return None
        return dd._Reading(
            1 if mask >= 0 else -1, tuple(1 if mask & (1 << j) else -1 for j in range(rule.width))
        )

    dummy = SimpleNamespace(
        rule=rule,
        n=len(left),
        arms=(3, 2, 1),
        good={3: good[0], 1: good[1] and None not in left, 2: good[2] and None not in right},
        observed={
            3: [read(rule.all)] * len(left),
            1: list(map(read, left)),
            2: list(map(read, right)),
        },
    )
    return structure.Check(dummy, k)


def enumerate_region(d, left, right, k):
    maxima = set()
    for m in range(2**d):
        hits = [sum(t >= 0 and t & m == m for t in v) for v in (left, right)]
        uses_pair = max(hits) <= len(left) - k
        if m == (1 << d) - 1 and not uses_pair:
            return None
        if max(hits) >= k:
            maxima = {u for u in maxima if m & u != u}
            maxima.add(m)
        elif not uses_pair:
            return None
    return tuple(sorted(maxima))


def test_all_four_request_multisets_on_two_deadlines():
    choices = list(combinations_with_replacement(range(-1, 4), 4))
    for x, y in product(choices, repeat=2):
        oracle = enumerate_region(2, x, y, 3)
        check = votes(dd.Rule(2, 3), x, y, 3)
        audit = check.hindsight()
        assert audit.feasible == (oracle is not None)
        if audit.feasible:
            assert audit.maxima == oracle
        assert check.frozen() == (oracle == ())


def concrete(rule):
    rank = (0, 1, 2) if rule.width >= 3 else (0, 1)
    cost = 3 * (1 + len(pilot.family(rank)))
    return dd.Plan(
        rule,
        (150,) * rule.width,
        frozenset((-1, -2, -3)),
        cost,
        grades.design(cost, 4, 26 if len(rank) == 3 else 17),
    )


def test_sharp_at_two_thirds_with_actual_times():
    rule = dd.Rule(2, 3, ((1, 1), (2, 1)))
    plan = concrete(rule)
    vals = [(180, 20), (20, 180), (20, 20)]
    rows = [
        pilot.Block(
            i,
            plan.arms,
            {0: (300, 300), 3: (20, 20), 1: t, 2: (300, 300)},
            dict.fromkeys(plan.arms, True),
        )
        for i, t in enumerate(vals)
    ]
    panel = dd.Panel(plan, rows, dict.fromkeys(plan.arms, True))
    assert panel.complete(2)
    assert panel.hits(1, 1) == panel.hits(1, 2) == panel.misses(1, 3) == 2
    with pytest.raises(ValueError):
        structure.Check(panel, 2)
    assert not structure.Check(panel, 3).frozen()


def test_uncovered_is_exact_for_all_small_antichains():
    d = 4
    all_sets = (1 << d) - 1
    for length in range(3):
        for maximal in combinations(range(all_sets), length):
            if any(a & b in (a, b) for a, b in combinations(maximal, 2)):
                continue
            outside = {x for x in range(all_sets + 1) if not any(x & y == x for y in maximal)}
            desired = {x for x in outside if all(x == j or x & j != j for j in outside)}
            assert desired == set(structure.minimal_uncovered(all_sets, maximal))
    with pytest.raises(ValueError):
        list(structure.minimal_uncovered(7, (1, 2, 4)))


def test_distinct_branch_counts_and_unusable_fallback():
    f = dd.Rule(3, 3, ((5, 1), (6, 2)))
    test = votes(f, [5] * 10 + [-1] * 3, [6] * 10 + [-1] * 3, 10)
    assert test.frozen() and test.hindsight().maxima == (5, 6)
    assert (
        not votes(f, [5] * 10 + [-1] * 3, [6] * 10 + [-1] * 3, 10, good=(True, False, True))
        .hindsight()
        .feasible
    )
    other = votes(dd.Rule(3, 3), [5] * 10 + [-1] * 3, [6] * 10 + [-1] * 3, 10)
    assert not other.frozen() and other.hindsight().feasible
    repeat = votes(dd.Rule(3, 3, ((5, 1), (6, 1))), [5] * 13, [6] * 13, 10)
    assert not repeat.frozen() and repeat.hindsight().feasible
    assert not votes(dd.Rule(3, 3), [None] * 13, [-1] * 13, 10).hindsight().feasible


def test_random_concrete_actions_and_endpoint_equivalence():
    rng = Random(3199)
    for d in (3, 4, 7):
        all_sets = (1 << d) - 1
        for _ in range(65):
            arm = rng.choice((1, 3, 3, 3))
            cases = []
            if arm == 3:
                for m in rng.sample(range(all_sets), rng.randint(0, 4)):
                    if not any(m & x in (m, x) for x, _ in cases):
                        cases.append((m, rng.choice((1, 2))))
            rule = dd.Rule(d, arm, tuple(cases))
            plan = concrete(rule)
            n, k = plan.design.n, plan.design.k
            profiles = {
                a: tuple(rng.choice((30, 60, 160, 175, 300)) for _ in range(d)) for a in plan.arms
            }
            data = []
            for i in range(n):
                values = {0: (310,) * d, arm: (50,) * d}
                for a in plan.arms[2:]:
                    values[a] = tuple(t + rng.randint(-21, 21) for t in profiles[a])
                quality = {m: not m or rng.random() > 0.01 for m in plan.arms}
                data.append(pilot.Block(i, plan.arms, values, quality))
            panel = dd.Panel(plan, data, {m: rng.random() > 0.06 for m in plan.arms})
            assert structure.level(panel, k) == panel.level(k)
            for r in (0, 135, 2000):
                test = structure.Check(panel, k, r)
                assert test.frozen() == panel.complete(k, r)

                def feasible(j, plan=plan, all_sets=all_sets, arm=arm, panel=panel, k=k, r=r):
                    for a in plan.arms[1:]:
                        if j == all_sets and a != arm:
                            continue
                        if not panel.good[a] or panel.hits(a, j, r) < k:
                            continue
                        if all(panel.misses(b, j, r) >= k for b in pilot.subsets(a) if b != a):
                            return True
                    return False

                assert test.hindsight().feasible == all(feasible(j) for j in range(1 << d))


def test_at_equality_six_maxima_and_four_required_deadlines():
    # Both singletons hit the job on every row and each breaks one different stage.
    from kernsight import minimal

    def delays(j):
        return tuple(180 if b == j else 20 for b in range(6))

    rows = [
        pilot.Block(
            i,
            (0, 1, 2, 3),
            {0: (300,) * 6, 1: delays(i), 2: delays(i + 3), 3: (20,) * 6},
            dict.fromkeys(range(4), True),
        )
        for i in range(3)
    ]
    proposal = dd.plan(rows, minimal.Target((150,) * 6, (0, 1)), (0, 1))
    rule = proposal.rule
    assert len(rule.cases) == 6
    assert sorted([c for c, _ in rule.cases]) == [15, 23, 39, 57, 58, 60]
    panel = dd.Panel(concrete(rule), rows, dict.fromkeys(range(4), True))
    assert panel.complete(2)
    required = []
    for j in range(64):
        assert (rule.lookup(j) == 3) == ((j & 7).bit_count() >= 2 and (j >> 3).bit_count() >= 2)
        if rule.lookup(j) == 3:
            required.append(j)
            assert panel.hits(3, j) >= 2 and all(panel.misses(a, j) >= 2 for a in (1, 2))
        else:
            assert panel.hits(rule.lookup(j), j) >= 2
    assert min(j.bit_count() for j in required) == 4
    assert sum(j.bit_count() == 4 for j in required) == 9
    assert not panel.complete(3)
