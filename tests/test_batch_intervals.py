"""Exhaust small marked batches without bin recurrences or numerical tolerance."""

from collections import Counter
from fractions import Fraction
from itertools import product

import pytest

from kernsight import batch
from scripts import batch_intervals as check


def complete(atoms, thresholds, cap):
    total = Counter()
    for choices in product(*atoms):
        first = thresholds[0]
        k = sum(r <= first for r, truth in choices)
        if k < first or cap and k >= cap:
            continue
        if any(sum(r <= x for r, truth in choices) >= x for x in thresholds[1:]):
            continue
        v = sum(not truth and r <= first for r, truth in choices)
        total[k, 0] += 1
        total[k, 1] += v == 0
        total[k, 2] += v
    return total


@pytest.mark.parametrize("thresholds", [(1,), (3,), (1, 2), (2, 4), (1, 3, 5), (1, 2, 4, 6)])
def test_mutually_exclusive_thresholds(thresholds):
    rows = [
        [(1, False), (1, True), (7, True)],
        [(2, True), (7, True), (4, False)],
        [(1, True), (3, True), (3, False)],
        [(1, True), (2, True), (7, False)],
        [(3, True), (4, True), (4, False)],
        [(1, True), (1, False), (6, True)],
    ]
    weights = [(Counter(r for r, t in item), Counter(r for r, t in item if not t)) for item in rows]
    cap = 6 if len(thresholds) == 1 else None
    got, cells, _ = check.winner(3, weights, thresholds, cap)
    truth = complete(rows, thresholds, cap)
    for k in range(7):
        for j in range(3):
            loss = Fraction(truth[k, j], 3**6) * check.UNIT - got.get(k, [0] * 3)[j]
            assert 0 <= loss <= 7 * cells


@pytest.mark.parametrize("method", batch.METHODS)
def test_enclosures_contain_all_operating_characteristics(method):
    # n=7...10 supports a mix of nontrivial, silent and fixed offers at M=6.
    entries = []
    for i in range(6):
        n = 7 + i % 4
        entries.append([i, [[n, n, True, 2], [n, n - 1, False, 2], [n, n - 2, True, 1]]])
    result = check.evaluate({"denominator": 7, "entries": entries}, method)
    decisions = []
    for _, outcomes in entries:
        values = []
        for n, k, truth, count in outcomes:
            values.append((batch.table(6, n, "iid", 1, method)[k], truth, count))
        decisions.append([*values, (7, False, 2)])
    total = Counter()
    for combo in product(*decisions):
        h = 1
        for _, _, weight in combo:
            h *= weight
        r = max(s for s in range(7) if sum(x <= s for x, _, _ in combo) >= s)
        bad = sum(x <= r and not ok for x, ok, _ in combo)
        total["nonempty"] += h * int(r > 0)
        total["silent"] += h * int(r == 0)
        total["any_error"] += h * int(bad > 0)
        total["true"] += h * (r - bad)
        total["false"] += h * bad
        total["false_fraction"] += Fraction(h * bad, max(1, r))
    for k, (a, b) in result["enclosures"].items():
        assert Fraction(a) <= Fraction(total[k], 7**6) <= Fraction(b)


def test_tails_use_valid_markov_bound_and_refuse_wide_interval():
    assert check.bound(Fraction(1, 2), 4, 3) == 0
    assert check.bound(Fraction(1, 2), 3, 3) == Fraction(1, 48)
    assert check.bound(Fraction(3), 2, 7) == 1
    with pytest.raises(ArithmeticError):
        check.evaluate({"denominator": 1, "entries": [[0, [[12, 12, True, 1]]]]}, "point", 0)
