import itertools
import random
from fractions import Fraction
from pathlib import Path

import pytest

from kernsight import finite, grades, pilot
from kernsight.minimal import Target

L = grades.Level
TARGET = Target((100, 100, 100), (0, 1), local=False)


def row(token, hit=(3,), invalid=()):
    keys = list(range(8))
    random.Random(token).shuffle(keys)
    return pilot.Block(
        token,
        tuple(keys),
        {k: (60 if k in hit else 160,) * 3 for k in keys},
        {k: k not in invalid for k in keys},
    )


def pick(d=3, rule="separate", m=3):
    return pilot.nominate([row(i, (m,)) for i in range(3)], TARGET, tuple(range(d)), rule=rule)


def test_integer_budget_and_bound():
    for cost, arms, available, expected in [
        (21, 4, 26, (13, 10)),
        (21, 2, 26, (26, 18)),
        (12, 4, 17, (16, 12)),
        (12, 2, 17, (16, 12)),
    ]:
        plan = grades.design(cost, arms, available)
        assert plan == grades.Design(*expected)
        assert plan.tail(Fraction(1, 2)) <= Fraction(1, 20)
        with pytest.raises(ValueError):
            grades.Design(plan.n, plan.k - 1)
    with pytest.raises(ValueError):
        grades.best(4)
    with pytest.raises(ValueError):
        grades.design(40, 4, 20, fixed=True)
    assert grades.FIXED.tail(Fraction(1, 2)) == Fraction(378, 8192)


def test_statement_levels_and_skipping_impossible_and_certain_conditions():
    choice = pick()
    assert choice.mask == 3
    all_pass = [row(i) for i in range(3, 16)]
    perfect = grades.decide(choice, all_pass, 13)
    assert perfect.claim == L.MATCHED
    assert perfect.subset_blocks == 10 and perfect.executions == 67
    assert perfect.full_cost == 73
    shared = [row(i, (1, 3) if i < 7 else (3,)) for i in range(3, 16)]
    assert grades.decide(choice, shared, 13).claim == L.RESTORE
    assert grades.decide(choice, shared, 13).subset_blocks == 4
    separate = [row(i, (1, 3) if i < 6 else ((2, 3) if i < 9 else (3,))) for i in range(3, 16)]
    assert grades.decide(choice, separate, 13).claim == L.MINIMAL
    four_missing = [row(i, invalid=(1,)) for i in range(3, 7)] + all_pass[4:]
    assert grades.decide(choice, four_missing, 13).claim == L.RESTORE
    assert grades.decide(choice, [row(i, ()) for i in range(3, 7)], 13).claim == L.NONE
    last = grades.decide(choice, all_pass[:-1] + [row(15, invalid=(3,))], 13)
    assert last.claim == L.NONE and last.invalid
    with pytest.raises(ValueError):
        grades.decide(choice, [row(0)], 13)


def test_no_observation_after_closure_or_prior_nomination():
    x = grades.Trial(pick(), 13)
    for n in range(3, 7):
        x.add(row(n, ()))
    assert not x.needed
    with pytest.raises(ValueError):
        x.add(row(16))
    with pytest.raises(ValueError):
        grades.Trial(pick(rule="pass"), 13)
    abstain = pilot.nominate([row(i, ()) for i in range(3)], TARGET, (0, 1), rule="separate")

    def unused():
        raise AssertionError("Access after abstention")
        yield

    assert grades.decide(abstain, unused(), 13).executions == 12


@pytest.mark.parametrize("mode", ["levels", "joint", "pass"])
def test_dense_equivalence_with_invalid_and_missing_subset_evidence(mode):
    rng = random.Random(8303)
    for i in range(500):
        d = 2 + i % 2
        mask = rng.choice((1, 2, 3, 3))
        item = pick(d, grades.PURPOSE[mode], mask)
        cap = 26 if d == 3 else 17
        trial = grades.Trial(item, cap, mode=mode, fixed=i % 3 == 0)
        b = trial.design
        full = []
        for j in range(3, 3 + b.n):
            hits = [m for m in (1, 2, 3) if rng.random() < (0.82 if m == mask else 0.2)]
            bad = [m for m in (1, 2, 3) if rng.random() < 0.01]
            observation = row(j, hits, bad)
            full.append(observation)
            if trial.needed:
                trial.add(observation.restrict(trial.needed))
        outcome = trial.result()
        votes = [r.witness(mask, TARGET, "separate") for r in full]
        counts = list(map(sum, zip(*votes, strict=True)))
        valid = all(r.valid[mask] for r in full)
        restore = counts[0] >= b.k
        minimal = min(counts) >= b.k
        joint = sum(map(all, votes)) >= b.k
        expected = 0
        if valid:
            if mode == "levels":
                expected = 3 if joint else (2 if minimal else int(restore))
            else:
                expected = int(restore) if mode == "pass" else 3 * int(joint)
        assert outcome.claim == expected
        assert outcome.executions <= outcome.full_cost <= 80


@pytest.fixture
def model(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import grade_external

    return grade_external


def test_nested_probability_reconstructs_fixed_horizon(model):
    rng = random.Random(63)
    for _ in range(30):
        weights = tuple(rng.randint(0, 2) for _ in range(8))
        r, m, j = model.nested(weights, grades.FIXED)
        assert r >= m >= j and m == finite.propagate(weights).accepts
    for d in (2, 3):
        for _ in range(20):
            ballots = tuple(sorted(rng.randrange(1 << model.ARMS[d]) for _ in range(8)))
            original = finite.expectation(ballots, d)
            for i, name in enumerate(["joint", "pass", "levels"]):
                row, _ = model.draws(ballots, d, name, False)
                factor = 8 ** (model.CAP[d] - 13)
                assert row["minimal"] == factor * original[i][0]
                assert row["overreach"] == factor * original[i][1]
                assert row["late"] == factor * original[i][2]


def test_entire_two_workload_population_bound(model):
    for ballots in itertools.combinations_with_replacement(range(8), 2):
        for sized in (True, False):
            output, _ = model.draws(ballots, 2, "levels", sized)
            assert output["overstated"] * 20 <= 2**20
            assert output["max_cost"] <= 80 * 2**20


def test_grade_replay_independent_of_held_and_veto(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import grade_study as g

    def make(i, hit=(3,)):
        return g.ps.mi.Row(
            i,
            (0, 1, 2, 3),
            {k: (60 if k in hit else 160,) * 2 for k in range(4)},
            dict.fromkeys(range(4), True),
        )

    first = [make(i) for i in range(10)]
    audit = [make(i) for i in range(10, 20)]
    good = [make(i) for i in range(20, 40)]
    failed = [make(i, ()) for i in range(20, 40)]

    def decide(held, valid):
        return list(
            g.rows(
                {"index": 0, "kind": "changed"},
                (first, [], audit),
                held,
                Target((100, 100), (0, 1), local=False),
                (0, 1),
                True,
                [True, True, True, valid],
            )
        )

    a, b, c = decide(good, True), decide(failed, True), decide(good, False)
    for u, v, z in zip(a, b, c, strict=True):
        assert u["minimal"] and v["late"] and z["veto"]
        assert u["claim"] == v["claim"] == z["claim"]
        assert u["executions"] == v["executions"] == z["executions"]
        assert u["selected_mask"] == v["selected_mask"] == z["selected_mask"] == 3
    summary = g.summary(g.pd.DataFrame.from_records(a))
    assert summary["sized-levels"]["full_cost"] == 76
    assert summary["sized-levels"]["matched"] == 1
    with pytest.raises(ValueError):
        decide(good[:-1] + [make(15)], True)


def test_three_slots_cost_and_agreement(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import grade_study as g

    for action, extent in ((1, 26), (5, 13)):
        batches = [[row(i, (action,)) for i in range(j, j + 10)] for j in (0, 10, 20)]
        strategies = g.propose(batches, TARGET, (0, 1, 2), True)
        assert all(x.claim and x.mask == action for x in strategies.values())
        assert strategies["sized-levels"].horizon == extent
        assert strategies["sized-levels"].full_cost == 73
        assert strategies["sized-pass"].horizon == 26
