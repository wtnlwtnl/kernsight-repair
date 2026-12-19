import ast
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from kernsight import amtrace as am
from kernsight import rcaeval as re
from kernsight.contrast import consecutive, contrast, prefix_threshold, signed_cusum
from kernsight.metrics import first_hits, paired_bootstrap


def test_whitelist_tracks_original_detector():
    path = Path("runtime/models/FirstModule/hgb_detector/scripts/run_leakfree_first_module.py")
    tree = ast.parse(path.read_text())
    declared = next(
        ast.literal_eval(k.value)
        for k in tree.body
        if isinstance(k, ast.Assign)
        and getattr(k.targets[0], "id", None) == "SAFE_DYNAMIC_FEATURES"
    )
    assert declared == am.RAW
    assert not set(am.ID + ["root_metric", "split", "z_cpi", "event_id"]) & set(am.RAW)


def test_am_prefix_invariance():
    x = np.random.default_rng(9).normal(size=(320, len(am.RAW)))
    a = am.host_features(x)
    x[91:] = 1e6
    np.testing.assert_allclose(a[:91], am.host_features(x)[:91], equal_nan=True)


def demo(n=330):
    rng = np.random.default_rng(2)
    return pd.DataFrame(
        {
            "time": np.arange(n) + 5000,
            "a_cpu": rng.uniform(1, 20, n),
            "b_cpu": rng.uniform(2, 4, n),
            "a_mem": rng.uniform(1e5, 2e6, n),
            "b_latency": rng.uniform(0.02, 0.04, n),
        }
    )


def test_external_prefix_and_clock_invariance():
    frame = demo()
    frame.loc[101:210, "a_mem"] = np.nan
    baseline = re.transform(frame)
    prefix = frame.iloc[:253].copy()
    prefix.time += 90000
    limited = re.transform(prefix)
    assert len(limited.times) == 50
    assert limited.times[0] == 95004
    np.testing.assert_allclose(baseline.design[:50], limited.design, rtol=1e-6)
    for name, y in limited.baselines.items():
        np.testing.assert_allclose(baseline.baselines[name][:50], y)
    with pytest.raises(ValueError):
        re.pack(frame.assign(a_bad_metric=3))
    with pytest.raises(ValueError):
        re.pack(frame.drop(index=1))


def test_no_cross_node_overlap():
    e = pd.DataFrame(
        {
            "node_id": ["a", "b"],
            am.START: [60, 0],
            am.END: [120, 0],
            "split": ["train", "test"],
            "root_metric": ["cpi", "mpki"],
        }
    )
    r = pd.DataFrame(
        {
            "node_id": ["a", "a", "a", "b"],
            "t_window": [0, 60, 120, 0],
            "split": ["train"] * 3 + ["test"],
        }
    )
    idx = am.align(r, e)
    assert idx.index.tolist() == [1, 3]
    assert am.triggers(idx.key, np.ones(4), 0.5, 4).tolist() == [0, 3]
    with pytest.raises(ValueError):
        am.align(r.assign(split=["train", "val", "train", "test"]), e)


def test_disjoint_alarms_and_duplicates():
    hits, a = first_hits([10, 30, 60], [21, 34, 60], [8, 10, 12, 20, 40, 60])
    assert hits.tolist() == [0, 2] and a.tolist() == [1, 5]
    assert not len(first_hits([10], [20], [])[0])
    with pytest.raises(ValueError):
        first_hits([1, 5], [7, 9], [2, 8])


def test_monitor_uses_only_the_same_sustained_candidate():
    raw = np.zeros((46, 2))
    raw[35:39, 0] = [1, 0, 1, 0]
    raw[38:40, 1] = 1
    assert re.first_alarm(re.alarm_scores(raw), 0.7) == 39
    assert re.first_alarm(re.alarm_scores(raw), 1) is None
    assert re.rank_at(np.ones(4), list("abcd"), "d") == [0.25, 0.75]


def test_alarm_before_injection_never_gets_credit():
    st = re.transform(demo())
    z = np.zeros((len(st.times), 2))
    z[36:40, 0] = 1
    result = re.evaluate(st, re.alarm_scores(z), 0.5, st.times[38], "a")
    assert result["early"] == 1 and result["detected"] == result["yield1"] == 0
    result = re.evaluate(st, re.alarm_scores(z), 0.5, st.times[37], "a")
    assert result["yield1"] == 1 and result["delay"] == 0


def test_reference_and_persistence():
    x = np.r_[np.zeros(35), np.ones(12)][:, None]
    d = contrast(x, history=25)
    assert d.persistence[34, 0] == 0 and d.persistence[40, 0] > 0
    # A jump has the same sign across nested means even at its first sample.
    assert d.persistence[35, 0] > 0
    flip = contrast(np.r_[np.ones(20), 3, 3, 0][:, None])
    assert flip.persistence[-1, 0] == 0
    assert np.isfinite(d.z).all()
    assert signed_cusum(x, 20)[-1, 0] > 20
    assert consecutive([1, 0, 1, 1], 2).tolist() == [-np.inf, 0, 0, 1]
    assert np.isinf(prefix_threshold([2, 5], 0.05))
    assert prefix_threshold(np.arange(19), 0.1) == 17


def test_paired_interval_uses_groups():
    d = paired_bootstrap([1, 1, 1], [0, 0, 0], ["a", "a", "b"], reps=200)
    assert d["clusters"] == 2 and d["ci95"] == [1.0, 1.0]
