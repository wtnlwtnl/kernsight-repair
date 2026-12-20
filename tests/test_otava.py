from __future__ import annotations

from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("otava_trial")


def test_capture_prefix_without_future_data(trial):
    data = np.arange(1, 61).reshape(20, 3)
    step = 0

    def compare(x):
        nonlocal step
        n, d = divmod(step, 3)
        assert np.array_equal(x, data[: 17 + n, d])
        step += 1
        magnitude = (-0.7, 0.04, 0.051, 0.1)[n] if d else (0.05, 0.05, 0.05, 0.5)[n]
        return [
            SimpleNamespace(
                index=len(x) - 1, stats=SimpleNamespace(forward_rel_change=lambda: magnitude)
            )
        ], None

    result = import_module("otava_worker").run(data, compare)
    assert step == 12
    assert trial.readings(result, data.shape) == {
        "job": 16,
        "job5": 19,
        "hunter": 16,
        "hunter5": 18,
    }
    result["points"][2][2] = 19
    with pytest.raises(ValueError, match="split"):
        trial.readings(result, data.shape)


def test_detector_data_are_independent_of_metadata(trial):
    st = SimpleNamespace(times=np.array([[6, 3]]), expected=np.array([[1, 2]]))
    a = trial.request({"index": 7, "change": 24}, "test", st)
    assert a[1] == "[[3.0,6.0,1.5]]" and a == trial.request({"index": 7, "change": 20}, "test", st)
    with pytest.raises(ValueError):
        trial.readings({"ns": 1, "points": [[17, 1, 16, 0.04]] * 2}, (20, 3))
    with pytest.raises(ValueError):
        trial.readings({"ns": 1, "points": [[17, 1, 16, float("nan")]]}, (20, 3))


def test_posterior_uses_current_prefix_and_all_states(trial, monkeypatch):
    study = import_module("otava_study")
    seen = []

    def inspect(data, states):
        seen.append(len(data))
        assert states == len(data) + 1 and np.max(data[:, 0]) == 0 and data[:, 1].max() == 1
        assert data[:, 1].min() == 0
        return SimpleNamespace(
            discarded=np.zeros(1), mode=np.array([2, 3 if len(data) < 18 else 5])
        )

    monkeypatch.setattr(study.bayes, "bayesian", inspect)
    assert study.posterior(np.column_stack((np.ones(30), np.arange(30)))) == 17
    assert seen == [17, 18]
