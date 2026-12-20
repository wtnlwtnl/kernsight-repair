"""Cross-check matching extrema and measurement alignment on finite instances."""

from decimal import Decimal
from fractions import Fraction
from itertools import combinations_with_replacement, permutations, product
from random import Random
from statistics import median

import pytest

from kernsight.masking import Bounds, Panel, masking, no_saving
from scripts.cppperf_data import ns


def test_match_all_threshold_orders():
    for n in range(1, 5):
        for m in range(n + 1):
            for x in combinations_with_replacement((4, 5, 7), m):
                for y in combinations_with_replacement((3, 4, 5, 7), n):
                    counts = [
                        sum(5 * q >= 4 * p for p, q in zip(x, order)) for order in permutations(y)
                    ]
                    assert no_saving(x, y) == (min(counts), max(counts))


def exhaustive(total, labels):
    n = len(total.candidate)
    indices = range(n)
    allowed = [2 * x <= 3 * median(total.reference) for x in total.candidate]
    stage = [
        [2 * x > 3 * median(panel.reference) for x in panel.candidate] for panel in labels.values()
    ]
    all_job = set()
    stricter = set()
    for left, right in product(*(set(permutations(col)) for col in stage)):
        local = [allowed[i] and (left[i] or right[i]) for i in indices]
        all_job.add(sum(local))
        for order in permutations(total.reference):
            stricter.add(sum(local[i] and 5 * order[i] >= 4 * total.candidate[i] for i in indices))
    return tuple(Bounds(Fraction(min(a), n), Fraction(max(a), n)) for a in (all_job, stricter))


def test_joint_extrema_with_shared_job_and_two_test_limits():
    rng = Random(53472)
    for n in range(1, 5):

        def panel(n=n):
            return Panel(*(tuple(rng.choices([4, 5, 6, 7, 8, 10, 12], k=n)) for _ in range(2)))

        for _ in range(70):
            job = panel()
            labels = {"b": panel(), "a": panel()}
            got = masking(job, labels)
            assert (got.masked, got.without_saving) == exhaustive(job, labels)
            assert got.masked.lower == masking(job, {got.witness: labels[got.witness]}).masked.lower


def test_different_vector_lengths_and_equality():
    job = Panel((12, 12, 12, 13), (8, 8, 8, 8))
    test = Panel((8, 10, 12), (6, 6, 6))
    x = masking(job, {"z": test, "a": test})
    assert x.witness == "a" and x.late == Fraction(2, 3)
    assert x.suite == Fraction(3, 4)
    assert x.masked == Bounds(Fraction(5, 12), Fraction(3, 4))
    assert x.masked.category == "some" and x.without_saving.category == "none"
    assert Bounds(Fraction(0), Fraction(1, 2)).category == "none"
    assert Bounds(Fraction(1, 2), Fraction(1)).category == "some"
    assert Bounds(Fraction(51, 100), Fraction(1)).category == "every"


def test_clock_and_two_missing_rows_are_adverse():
    suite = Panel((19,) * 30, (20,) * 30)
    tests = {"t": Panel((16,) * 28, (10,) * 28)}
    assert masking(suite, tests).without_saving.lower == 1
    assert masking(suite, tests, complete_to=30).without_saving.lower == Fraction(28, 30)
    assert masking(suite, tests, clock=1).masked.upper == 0
    tests["t"] = Panel((16,) * 28, (9,) * 15 + (14,) * 13)
    assert masking(suite, tests).masked.lower == 1
    assert masking(suite, tests, complete_to=30).masked.lower == 0
    assert masking(suite, {"suite": suite}, complete_to=29) is None
    assert masking(suite, {}) is None


def test_clock_and_name_integrity():
    assert ns(Decimal("0.0000000025")) == 2
    assert ns(Decimal("0.0000000035")) == 4
    for value in (0, False, -2, Decimal("0.00000000001")):
        with pytest.raises(ValueError):
            ns(value)
    for times in ((1, 2), (1, 0), (True,)):
        with pytest.raises(ValueError):
            Panel(times, (1,))
    job = Panel((3,), (3,))
    for options in ({"job": 0}, {"local": True}, {"clock": -1}, {"complete_to": -1}):
        with pytest.raises(ValueError):
            masking(job, {"t": job}, **options)
    with pytest.raises(ValueError):
        masking(job, {"": job})
    with pytest.raises(ValueError):
        no_saving((1, 2), (2,))
