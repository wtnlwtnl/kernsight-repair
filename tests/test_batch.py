"""Check small exact allocations, adaptive menus and individual batch selections."""

import itertools
import math
import random
from fractions import Fraction

import numpy as np
import pytest

from kernsight import batch
from scripts import batch_study


def test_envelope_matches_reflection_and_known_example():
    for n in range(1, 27):
        one = batch.envelope(n, "serial", 1)
        for k in range(n // 2 + 1, n + 1):
            reflected = math.comb(n, k) + 2 * sum(math.comb(n, h) for h in range(k + 1, n + 1))
            assert one[k] == reflected
    assert batch.envelope(13, "serial")[11] == 106
    assert batch.envelope(13, "serial", 715)[11] == 1093
    assert batch.envelope(13, "serial", 714)[11] < 1093
    assert batch.envelope(13, "iid", 2001)[10] == 378
    assert batch.envelope(13, "iid") == batch.envelope(13, "iid", 2001)


@pytest.mark.parametrize("n", [1, 5, 8, 13, 16, 26])
@pytest.mark.parametrize("m", [1, 2, 120, 4096])
@pytest.mark.parametrize(("model", "levels"), [("iid", 1), ("serial", 1), ("serial", 2001)])
def test_schedules(n, m, model, levels):
    tail = batch.envelope(n, model, levels)
    for name in batch.CONTROLLED:
        r = batch.table(m, n, model, levels, name)
        assert len(r) == n + 1 and all(x >= y for x, y in itertools.pairwise(r))
        assert batch.cost(m, r, tail) <= batch.ALPHA
        if name in ("strongest", "filled"):
            # No attainable one-notch improvement while preserving the other offers.
            for k in range(n // 2 + 1, n + 1):
                if r[k] == 1 or (k < n and r[k + 1] == r[k]):
                    continue
                improved = list(r)
                improved[k] -= 1
                assert batch.cost(m, improved, tail) > batch.ALPHA
    initial = batch.table(m, n, model, levels, "spread")
    filled = batch.table(m, n, model, levels, "filled")
    assert all(x <= y for x, y in zip(filled, initial, strict=True))


def test_exact_integer_bound_and_lexicographic_choice():
    n, m = 8, 5
    tail = batch.envelope(n, "iid")
    feasible = []
    for x in itertools.combinations_with_replacement(range(1, m + 2), n - n // 2):
        required = [m + 1] * (n // 2 + 1) + list(reversed(x))
        cost = sum(
            Fraction(math.comb(n, k) * m, required[k] * (1 << n))
            for k in range(n + 1)
            if required[k] <= m
        )
        assert cost == batch.cost(m, required, tail)
        if cost <= batch.ALPHA:
            feasible.append(x)
    assert batch.table(m, n, "iid", 1, "strongest")[n // 2 + 1 :] == min(feasible)[::-1]
    assert batch.table(4096, 16, "iid", 1, "bonferroni")[-1] == 4097
    assert batch.table(4096, 16, "iid", 1, "strongest")[-1] == 2


def test_mass_matched_all_null_coupling():
    # Three trials with six iid fair votes per trial. The dependence
    # concentrates a chosen count on exactly its required number of trials.
    n, m = 6, 3
    r = batch.table(m, n, "iid", 1, "strongest")
    weight = [Fraction(math.comb(n, k), 2**n) for k in range(n + 1)]
    selected = [k for k in range(n + 1) if r[k] <= m]
    assert selected
    events = {k: m * weight[k] / r[k] for k in selected}
    total = sum(events.values())
    assert total == batch.cost(m, r, batch.envelope(n, "iid")) <= 1
    for k, prob in events.items():
        assert prob * Fraction(r[k], m) == weight[k]
        rows = [[0] * k + [-1] * (n - k)] * r[k] + [[-1] * n] * (m - r[k])
        answer = batch.select(rows, model="iid", levels=1, method="strongest")
        assert answer.count(0) == r[k]


def test_batch_selection_matches_brute_with_unequal_lengths():
    draw = random.Random(1127)
    for method in batch.METHODS:
        for _ in range(10):
            frontiers = []
            for _i in range(20):
                n = draw.choice([0, 13, 26])
                frontiers.append(
                    sorted(
                        draw.choices([-1, 0, 1, 2, 3], weights=[2, 1, 1, 3, 2], k=n), reverse=True
                    )
                )
            result = batch.select(frontiers, model="serial", levels=4, method=method)
            for count in range(len(frontiers), 0, -1):
                expected = []
                for row in frontiers:
                    eligible = [
                        v
                        for v in range(4)
                        if row
                        and batch.table(len(frontiers), len(row), "serial", 4, method)[
                            sum(x >= v for x in row)
                        ]
                        <= count
                    ]
                    expected.append(max(eligible, default=-1))
                if sum(x >= 0 for x in expected) >= count:
                    assert expected == result
                    break
            else:
                assert all(v == -1 for v in result)


def test_reject_invalid_inputs():
    for x in (0, -1, False, 0.5):
        with pytest.raises(ValueError):
            batch.table(x, 13, "serial")
    for bad in [[], [[0, 1]], [[True]], [[2]], [[-2]]]:
        with pytest.raises(ValueError):
            batch.select(bad, model="iid", levels=2)
    assert batch.select([[], []], model="serial", levels=2) == [-1, -1]
    with pytest.raises(ValueError):
        batch.select([[]], model="other", levels=2)


def test_sparse_sample_and_fixed_recursion():
    doc = {
        "denominator": 10,
        "entries": [
            [1, [[13, 13, False, 1], [13, 13, True, 3]]],
            [2, [[13, 13, False, 2]]],
            [3, []],
        ],
    }
    exact = batch_study.fixed(doc, "point")
    assert exact["true"] == pytest.approx(0.3)
    assert exact["false"] == pytest.approx(0.3)
    assert exact["silent"] == pytest.approx(0.48)
    # One false on trial 1 only, one on 2 only, both false or one false of two.
    assert exact["false_fraction"] == pytest.approx(0.08 + 0.12 + 0.02 + 0.03)
    cells, counts = batch_study.sample(doc, 143, 30000)
    assert max(counts.sum(axis=0)) <= 2
    for method in batch.METHODS:
        selected, bad = batch_study.selection(cells, counts, 3, method)
        assert np.all(bad <= selected)
        assert np.all(selected == counts.sum(axis=0))
        check = batch_study.statistics(selected, bad)
        assert abs(check["false_fraction"]["mean"] - 0.25) < 0.015
