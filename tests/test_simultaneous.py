from fractions import Fraction

import pytest

from kernsight import grades, pilot
from kernsight import simultaneous as sim
from kernsight.minimal import Target

GOAL = Target((120, 120, 120), (0, 1))


def row(i, hits, invalid=()):
    return pilot.Block(
        i,
        tuple(range(8)),
        {j: (60 if j in hits else 130,) * 3 for j in range(8)},
        {j: j not in invalid for j in range(8)},
    )


def test_critical_points_and_error_check():
    for d, plan, naive in [(2, (18, 14), (18, 13)), (3, (11, 10), (11, 9))]:
        assert sim.design(d) == grades.Design(*plan)
        assert sim.design(d, False) == grades.Design(*naive)
        corrected = sim.fair_null(d, True)
        assert corrected["any_pass"] <= corrected["bound"] <= 0.05
        assert sim.fair_null(d, False)["any_singleton"] > 0.05
        f = d * (d + 1) // 2
        assert sim.design(d).tail(Fraction(1, 2)) * f <= Fraction(1, 20)
    with pytest.raises(ValueError):
        sim.design(4)


def test_order_and_different_statements():
    all_rows = [row(i, {3, 6}) for i in range(11)]
    a = sim.decide(all_rows, GOAL, (0, 1, 2))
    assert a.claim == grades.Level.MATCHED and a.mask == 3 and a.executions == 77
    assert sim.decide(all_rows, GOAL, (2, 1, 0)).mask == 6
    all_rows[0] = row(0, {1, 3, 6})
    all_rows[1] = row(1, {2, 3, 6})
    assert sim.decide(all_rows, GOAL, (0, 1, 2)).claim == grades.Level.MINIMAL
    assert sim.decide(all_rows, GOAL, (0, 1, 2), "joint").mask == 6
    all_rows[2] = row(2, {3, 6}, (1,))
    assert sim.decide(all_rows, GOAL, (0, 1, 2)).mask == 6
    assert sim.decide(all_rows, GOAL, (0, 1, 2), "pass").mask == 3
    all_rows[3] = row(3, {3, 6}, (3,))
    assert sim.decide(all_rows, GOAL, (0, 1, 2), "pass").mask == 6
    with pytest.raises(ValueError):
        sim.decide(all_rows + all_rows[:1], GOAL, (0, 1, 2))


def test_unequal_power_is_part_of_the_comparison():
    batch = [row(i, {1} if i < 9 else set()) for i in range(11)]
    assert sim.decide(batch, GOAL, (0, 1, 2)).mask == 0
    assert sim.decide(batch, GOAL, (0, 1, 2), corrected=False).mask == 1
    assert not sim.decide([row(i, ()) for i in range(18)], GOAL, (2, 0)).mask


def test_exact_selection_on_all_sequences():
    import itertools

    from kernsight import family_exact as calc

    for d, ballots, plan in [
        (2, (1, 3, 4), grades.Design(8, 7)),
        (3, (6, 25, 45), grades.Design(8, 7)),
        (3, (25, 45), grades.Design(11, 10)),
        (2, (4, 5), grades.Design(18, 14)),
    ]:
        for mode in ("pass", "levels", "joint"):
            tests, witnesses, facts = calc.specification(ballots, d, mode)
            nominal, strong = calc.ordered(tests, witnesses, len(ballots), plan)
            direct = [0] * len(tests)
            strong_count = [0] * len(tests)
            if len(ballots) == 2:
                batch = (
                    (([0] * (plan.n - k) + [1] * k), calc.math.comb(plan.n, k))
                    for k in range(plan.n + 1)
                )
            else:
                batch = ((seq, 1) for seq in itertools.product(range(len(ballots)), repeat=plan.n))
            for seq, weight in batch:
                for i, sets in enumerate(tests):
                    if all(sum(bool(e & (1 << j)) for j in seq) >= plan.k for e in sets):
                        direct[i] += weight
                        w = witnesses[i]
                        if w is not None and sum(bool(w & (1 << j)) for j in seq) >= plan.k:
                            strong_count[i] += weight
                        break
            assert direct == nominal and strong == strong_count
            out, flag = calc.counts(ballots, d, mode, plan)
            assert flag == any(f[0] for f in facts)
            assert out["abstain"] == len(ballots) ** plan.n - sum(direct)


def test_exact_family_bound_on_many_small_histograms():
    import itertools

    from kernsight import family_exact as calc

    for d, profiles in [
        (2, itertools.combinations_with_replacement(range(8), 4)),
        (3, itertools.combinations_with_replacement(range(64), 2)),
    ]:
        n = sim.design(d).n
        for group in profiles:
            for mode in ("pass", "levels", "joint"):
                totals, _ = calc.counts(group, d, mode)
                assert 20 * totals["overstated"] <= len(group) ** n
