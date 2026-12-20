import importlib
import math
from pathlib import Path

import numpy as np
import pytest
from scipy.linalg import logm

from kernsight import correlation as c
from kernsight import pilot


def test_constant_independent_of_other_channels():
    m, n = c.matrix([[0.1, 2, 1], [0.1, 4, 2], [0.1, 6, 3]])
    assert n == 1
    assert np.allclose(m[0], [1, 0, 0])
    assert np.allclose(m.diagonal(), [1, 1, 1])
    assert np.linalg.eigvalsh(m).min() > 0
    assert m[1, 2] == pytest.approx(1 - c.SHRINK)
    for method in c.METHODS:
        assert np.isfinite(c.coordinates(m, method)).all()


def embedding(x, method):
    # Independent checks using correlation coefficients and a general matrix logarithm.
    b = np.corrcoef(x.T) * (1 - c.SHRINK) + c.SHRINK * np.eye(x.shape[1])
    if method == "euclidean":
        return logm(b)
    l = np.linalg.cholesky(b)
    return np.tril(l, k=-1) + np.diag(np.log(l.diagonal()))


@pytest.mark.parametrize("method", c.METHODS)
def test_prior_center_and_max_radius(method):
    x = np.random.default_rng(121).normal(size=(32, 4))
    z = [embedding(x[i - 9 : i + 1], method) for i in range(9, len(x))]
    chart = c.Online(10, method)
    result = [chart.add(row) for row in x]
    assert result[:16] == [None] * 16
    score = 0.0
    for i in range(16, len(x)):
        prior = z[: i - 9]
        mean = sum(prior) / len(prior)
        radius = max(np.linalg.norm(row - mean) for row in prior)
        score = max(0, score + np.linalg.norm(z[i - 9] - mean) - radius)
        assert result[i] == pytest.approx(score, abs=1e-10)


@pytest.mark.parametrize("width", [10, 20])
@pytest.mark.parametrize("method", c.METHODS)
def test_causality_and_first_eligible_window(width, method):
    x = np.random.default_rng(313).uniform(0.8, 1.2, (40, 6))
    y = x.copy()
    y[26:] = 300
    a, b = c.Online(width, method), c.Online(width, method)
    test = [a.add(r) for r in x]
    assert test[:26] == [b.add(r) for r in y][:26]
    eligible = max(width, 16)
    assert all(v is None for v in test[:eligible])
    assert all(v is not None for v in test[eligible:])
    assert len(a.points) == len(x) - width + 1


def test_same_constant_channel_after_mean_shift_has_no_new_correlations():
    # One channel moves. All other channels remain constant, including across the switch.
    rows = [[20 + 300 * (i >= 22), 1, 2] for i in range(40)]
    for method in c.METHODS:
        assert c.Online(10, method).first(rows, 0.0) is None


@pytest.mark.parametrize("method", c.METHODS)
def test_synchronized_to_anticorrelated_without_changing_single_channel_counts(method):
    pairs = [[1, 1], [3, 3]] * 10
    reversed_pairs = [[1, 3], [3, 1]] * 10
    assert all(sorted(r) == sorted(s) for r, s in zip(zip(*pairs), zip(*reversed_pairs)))
    stream = iter(pairs + reversed_pairs)
    assert c.Online(10, method).first(stream, 0.05) == 20
    assert len(list(stream)) == 19


def test_order_statistic_uses_horizon_and_is_strict():
    assert c.cutoff(range(224)) == 213
    assert c.cutoff(range(256)) == 244
    with pytest.raises(ValueError):
        c.cutoff([0, 1, 2])
    with pytest.raises(ValueError):
        c.cutoff([math.nan] * 80)
    chart = c.Online()
    with pytest.raises(ValueError):
        chart.first([], -1)
    chart.add([1, 2])
    with pytest.raises(ValueError):
        chart.add([1, 2, 3])
    assert chart.position == 0


def test_nomination_and_support_separate(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    study = importlib.import_module("alarm_rules")
    arms = tuple(range(7))
    guards = dict.fromkeys(arms, True)

    def make(i, failed=False):
        t = {0: (300, 300, 100), 1: (50, 200, 100), 2: (200, 50, 100), 3: (50, 50, 100)}
        t.update({a: t[0] for a in (4, 5, 6)})
        if failed:
            t[3] = t[0]
        return pilot.Block(i, arms, t, guards)

    rows = [make(i) for i in range(30)]

    def result(held):
        return study.decision(rows, held, guards, (0, 1, 2), (150, 150, 150), True)

    a = result([make(i) for i in range(100, 120)])
    b = result([make(i, True) for i in range(100, 120)])
    assert a["issued"] == b["issued"] and a["choice"] == b["choice"] == 3
    assert study.success(a) and not study.success(b) and not study.success(a, "switch")
    with pytest.raises(ValueError):
        result(rows[:20])
