import numpy as np
import pandas as pd
import pytest

from kernsight import amtrace as am
from kernsight.persistent import Schedule, emit, extra_times, validation


def test_one_alarm_per_run_and_no_lookahead():
    key = 60 * np.arange(13)
    state = np.array([0.0, 1.0, 1.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.0, 1.0])
    fast = np.zeros(len(state))
    fast[[2, 9, 11]] = 1
    policy = {"threshold": 0.5, "gap": 0}
    rule = Schedule(0.5, 3, 0)
    all, slow = emit(key, fast, state, policy, rule)
    assert list(all) == [2, 8, 9, 11]
    assert list(slow) == [False, True, False, False]
    for k in range(len(state) + 1):
        a, b = emit(key[:k], fast[:k], state[:k], policy, rule)
        assert np.array_equal(a, all[all < k]) and np.array_equal(b, slow[all < k])


def test_ignores_incomplete_runs_gaps_and_fast_ties():
    k = np.array([0, 60, 120, 300, 360, 420, 480, 540])
    s = np.array([0, 1, 1, 1, 1, 1, 1, 1.0])
    f = np.array([0])
    assert list(extra_times(k, s, f, Schedule(0.7, 3, 6))) == [5]
    assert list(extra_times(k, s, f, Schedule(0.7, 3, 7))) == []
    assert list(extra_times(k, s, np.array([5]), Schedule(0.7, 3, 0))) == []
    assert list(extra_times(k, s, np.array([], dtype=int), None)) == []
    with pytest.raises(ValueError):
        extra_times(k, s, f, Schedule(0.7, 0, 6))


def test_validation_budget_preserves_disabled_option():
    x = np.arange(20) * 60
    rows = pd.DataFrame({"node_id": ["v"] * 20, "t_window": x, "split": ["val"] * 20})
    truth = pd.DataFrame(
        {
            "node_id": ["v"] * 2,
            "start_t_window": [180, 420],
            "end_t_window": [180, 540],
            "split": ["val"] * 2,
            "root_metric": ["cpi", "cpi"],
        }
    )
    clock = am.align(rows, truth)
    p = np.zeros(20)
    p[[3, 7]] = 1
    top = np.array(["cpi"] * 20)
    c = validation(clock, p, {"threshold": 0.5, "gap": 0}, np.ones(20), top, top)
    assert c["0.1"]["rule"] is None and c["0.1"]["f1"] == 1.0
