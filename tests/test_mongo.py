"""Alignment, timing and weighting tests. Does not need pymongo, Otava or BIPeC."""

from importlib import import_module
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import mannwhitneyu


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("mongo_study")


def test_ranks_against_scipy_with_ties(study):
    rng = np.random.default_rng(2324)
    for _ in range(80):
        x, y = rng.integers(0, 8, size=(2, 12))
        expected = mannwhitneyu(
            x, y, use_continuity=True, alternative="two-sided", method="asymptotic"
        )
        assert study.mann_whitney(x, y) == pytest.approx(expected.pvalue, abs=1e-14)
    assert study.mann_whitney([1] * 12, [1] * 12) == 1


def test_runs_require_a_second_reading(study):
    assert study.starts(np.array([1] * 16 + [1.25] * 2 + [1.26] * 4 + [1, 2, 1, 2, 2]), 1.25) == [
        18,
        25,
    ]
    assert study.starts(np.array([1] * 16 + [2]), 1.25) == []
    assert study.starts(np.array([1] * 16 + [2, 2, 1, 2, 2]), 1.25) == [16, 19]
    assert study.starts(np.array([1, 3] * 8 + [3, 3]), 1.25) == []


def test_revision_equal_weight_with_mixed_commit(study):
    labels = [("a", True)] * 20 + [("b", True), ("b", False), ("c", False)]
    score = study.measure(
        [{"commit": c, "positive": x} for c, x in labels], [True] * 20 + [False, False, False]
    )
    assert score["balanced"] == 0.75
    assert score["confirmed_rate"] == 0.5
    assert score["dismissed_rate"] == 0
    assert score["alert"] == {"tp": 20, "fn": 1, "fp": 0, "tn": 2}
    assert score["any"] == {"tp": 1, "fn": 1, "fp": 0, "tn": 1}
    assert study.measure([{"commit": "a", "positive": True}], [True])["balanced"] is None


def test_coverage_and_direction(study):
    r = {"values": [2] * 400 + [1] * 12, "metric": "ops_per_sec", "percent_change": -50}
    short, long, first = list(study.trial.windows(r))
    assert (short[2], long[2], first[2]) == ([35], [411], list(range(16, 36)))
    assert np.array_equal(short[1], long[1][-36:])
    assert np.array_equal(study.trial.normalize(first[1]).ravel(), [1] * 24 + [2] * 12)
    r.update(metric="Latency95thPercentile")
    assert len(list(study.trial.windows(r))) == 2
    r.update(percent_change=0, values=[1] * 36)
    assert len(list(study.trial.windows(r))) == 1


def test_first_up_is_charged_by_arrival(study):
    data = np.array([1] * 18 + [0.5] * 6 + [1.5] * 12)
    scan = {
        "points": [[23, 0, [18]], [29, 0, [18, 24]]],
        "forward": [[23, [-0.5]], [29, [-0.5, 2.0]]],
    }
    for method in study.BATCH:
        assert study.first_up(data, method, scan) == 29
        data[30:] = 0.01
        assert study.first_up(data, method, scan) == 29
    scan["points"] = [[22, 0, [15]]]
    assert study.first_up(data, "bipec", scan) is None


def test_filter_excludes_identity_conflicts(study):
    data = study.cohort
    k = ["main", "host", "task", "test", "AverageLatency", {}]
    q = [
        k,
        False,
        {"evg_create_date": 0, "commit_date": 0},
        list(range(36)),
        {24: (24, "a", "x")},
        [24, "true_positive", 15, None, "a", "x"],
        [1] * 36,
    ]
    assert data.exclusion(*q) is None
    for idx, value, reason in [
        (1, True, "suspect"),
        (2, {"evg_create_date": 1}, "dates"),
        (3, [1, 2, 2], "order"),
        (4, {}, "missing_order"),
        (4, {24: (24, "b", "x")}, "commit"),
        (4, {24: (24, "a", "y")}, "result_id"),
        (6, [1] * 35, "window"),
        (6, [1] * 35 + [0], "nonpositive_or_missing"),
    ]:
        alt = q.copy()
        alt[idx] = value
        assert data.exclusion(*alt) == reason
    assert data.identity({"args": {"n": 1}}) == data.identity({"args": {"n": 1.0}})


def test_synthetic_aggregation_and_corruption(study):
    r = {
        "id": "x",
        "commit": "a",
        "project": "main",
        "test": "j",
        "order": 180,
        "series": "demo",
        "values": [1] * 24 + [2] * 12,
        "metric": "AverageLatency",
        "percent_change": 100,
        "label": "true_positive",
    }

    def item(calls):
        a = {
            "ns": 1,
            "errors": [],
            "constant": 0 if calls == 1 else 8,
            "calls": calls,
            "points": [[35, 0, [26]]],
        }
        return {"bipec": a, "otava": {**a, "forward": [[35, [1.0]]]}}

    doc = {"id": "x", "results": {"short": item(1), "first": item(20)}}
    dec = study.classify(r, doc)
    assert dec["distance"] == {
        "short_otava": 2,
        "short_bipec": 2,
        "short_two05": 0,
        "short_two25": 0,
    }
    assert dec["first"] == {"two25": 25, "two05": 25, "otava": 35, "bipec": 35}
    assert all(dec["known"].values())
    doc["results"]["short"]["otava"]["forward"][0][0] = 34
    with pytest.raises(ValueError, match="Unaligned"):
        study.classify(r, doc)
