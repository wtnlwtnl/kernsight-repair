from fractions import Fraction
from itertools import product
from math import comb, prod

import pytest

from kernsight import limits


def brute(m, n, alpha):
    """Labeled bit strings, with all m single-null probability calculations."""
    items = []
    for stream in product((0, 1), repeat=n * m):
        valid = [stream[i * n : i * n + n] for i in range(m)]
        prob = [Fraction(4 ** sum(row), 5**n) for row in valid]
        alternative = prod(prob)
        null = sum(alternative / x / 2**n for x in prob) / m
        items.append((alternative / null, alternative, null))
    score = Fraction(0)
    for _, p, q in sorted(items, reverse=True):
        take = min(1, alpha / q)
        score += take * p
        alpha -= take * q
        if not alpha:
            break
    return score


@pytest.mark.parametrize(("m", "n"), [(1, 5), (2, 3), (3, 3), (4, 2), (1, 1)])
@pytest.mark.parametrize("level", [Fraction(0), Fraction(1, 20), Fraction(1, 5), Fraction(1)])
def test_mixture_relaxation_against_full_sample_space(m, n, level):
    points = limits.mixture_atoms(m, n)
    lr = [x / y for x, y in points]
    assert lr == sorted(lr, reverse=True)
    assert limits.upper(m, n, level) == brute(m, n, level)


def test_single_coordinate_is_randomized_binomial_boundary():
    n = 13
    p0 = Fraction(sum(comb(n, j) for j in range(10, n + 1)), 2**n)
    take = (limits.ALPHA - p0) / Fraction(comb(n, 9), 2**n)
    assert 0 < take < 1
    mass = sum(comb(n, j) * 4**j for j in range(10, n + 1)) + take * comb(n, 9) * 4**9
    assert limits.upper(1, n) == mass / 5**n


def test_alpha_controls_an_individual_condition():
    # At a fixed horizon, all marginals being 0.8 is different from all but one being certain.
    t = limits.census()["widths"]
    assert 0.76 < t["2"]["balanced_power_ceiling"] < 0.77
    assert 0.31 < t["3"]["balanced_power_ceiling"] < 0.32
    assert t["3"]["independent"] < 0.01
    assert 79 < t["3"]["mean_executions_lower"] < 80
    assert all(v["independent"] <= v["balanced_power_ceiling"] for v in t.values())


def test_invalid_inputs():
    with pytest.raises(ValueError):
        limits.upper(0, 2)
    with pytest.raises(ValueError):
        limits.upper(7, 8, 0.05)
    with pytest.raises(ValueError):
        limits.lower(0)
    with pytest.raises(ValueError):
        limits.lower(1, rate=0.5)
    with pytest.raises(ValueError):
        limits.lower(1, power=0.01)
