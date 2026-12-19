from itertools import permutations

import numpy as np
import pandas as pd
import pytest
from threadpoolctl import threadpool_limits

from kernsight import propagation_study as st


def casevalues(n=5):
    return np.random.default_rng(17).exponential(size=(st.BINS, n, len(st.COLUMNS)))


def test_held_out_types_and_purged_clock():
    n = 60
    meta = pd.DataFrame(
        {"start": np.arange(n) * 80, "end": np.arange(n) * 80 + 180, "type": np.arange(n) % 9}
    )
    folds = st.split(meta)
    a, b, c = folds.pop("time")
    assert len(a) == 28 and len(b) == 10 and len(c) == 18
    assert meta.end.iloc[a].max() < meta.start.iloc[b].min()
    assert meta.end.iloc[b].max() < meta.start.iloc[c].min()
    seen = []
    for train, cal, test in folds.values():
        assert not set(meta.type[train]) & set(meta.type[cal])
        assert not set(meta.type[test]) & set(meta.type[cal])
        assert not set(meta.type[test]) & set(meta.type[train])
        seen.extend(test)
    assert sorted(seen) == list(range(n))


def test_origin_free_design_and_identical_baseline_history():
    x = casevalues()
    all_x, all_ctl = st.transform(x)
    part, ctl = st.transform(x[:-12])
    np.testing.assert_array_equal(part, all_x[:-12])
    np.testing.assert_array_equal(ctl, all_ctl[:, :-12])
    y = x.copy()
    y[:, :, -2] += 100
    new, _ = st.transform(y)
    for method in ("M", "F"):
        np.testing.assert_array_equal(st.view(all_x, method), st.view(new, method))
    assert (st.view(all_x, "D") != st.view(new, "D")).any()
    assert st.view(all_x, "D1").shape[1] == 2 * len(st.COLUMNS)


def test_probability_of_covering_both_targets_matches_uniform_tie_breaking():
    rows = np.array(
        [[0, 0, 0, 0], [1, 1, 1, 0], [4, 2, 3, 1], [0, 2, 2, 1], [5, 6, 7, 7], [2, 1, 3, 0]]
    )
    for targets in ([1, 2], [3, 2], [1], [0, 2, 3]):
        truth = np.isin(np.arange(4), targets)
        hits = st.credit(rows, truth, len(targets))
        for j, x in enumerate(rows):
            orders = [v for v in permutations(range(len(x))) if (np.diff(x[list(v)]) <= 0).all()]
            want = np.mean(
                [
                    [v[0] in targets, bool(set(v[:3]) & set(targets)), set(v[:2]) == set(targets)]
                    for v in orders
                ],
                axis=0,
            )
            np.testing.assert_allclose(hits[j], want, atol=1e-14)
    assert not st.credit(rows, np.zeros(4, bool), 2).any()
    assert not st.credit(rows, np.array([1, 0, 0, 0]), 2)[:, 2].any()


def test_persistence_needs_two_successive_high_scores_at_one_service():
    s = np.array([[[5, 0], [0, 5], [0, 3], [0, 5]], [[3, 5], [3, 2], [2, 1], [1, 0]]])
    p = st.paths(s)
    assert p.tolist() == [[0, 3, 3], [3, 2, 1]]
    assert st.first(p[None, :, :], np.array([2.0, 3.0])).tolist() == [[2, -1]]


def test_cutoff_does_not_see_calibration_incident_or_second_alarm():
    rng = np.random.default_rng(90)
    candidates = 2
    m = len(st.METHODS)
    c = st.Case(None, None, np.array([True, False]), 1, 240)
    cases = [c] * 31
    cal = np.arange(30)
    test = [30]
    values = [rng.uniform(size=(m, len(st.CLOCK), candidates)) for _ in cases]
    for v in values:
        v[:, st.CLOCK >= 240] = 100
    values[-1][:, 2:4, 0] = 30  # Early alarm.
    section = st.sufficient(cases, cal, test, values)
    st._validate(cal, test, section)
    assert section["reference"].max() < 1
    info = pd.DataFrame({"offset": [240], "type": [2], "targets": [1]}, index=test)
    _, out = st.observations(info, section, 0.1)
    assert out.loc[out.when == "own", "early"].all()
    assert not out.loc[out.when == "common", "yield1"].any()
    assert out.loc[out.when == "known", "yield1"].eq(0.5).all()
    with pytest.raises(ValueError, match="Incomplete"):
        st._validate(cal[:-1], test, section)


def test_small_training_and_unlabelled_inference_agree():
    x, controls = st.transform(casevalues())
    a = st.Case(x, controls, np.array([True, False, False, False, False]), 1, 238)
    b = st.Case(x, controls, ~a.target, 4, 249)
    # The two test inputs differ in their labels only.
    with threadpool_limits(limits=1):
        scores = st.train_predict([a] * 6 + [b], np.arange(4), np.array([4]), np.array([5, 6]))
    assert len(scores) == 3
    assert scores[0].shape == (len(st.METHODS), len(st.CLOCK), 5)
    np.testing.assert_array_equal(scores[1], scores[2])


def test_full_evidence_replay_with_random_controls(tmp_path):
    n = 125
    types = np.arange(n) % 10
    clocks = np.arange(n) * 600
    ones = np.ones(n, dtype=int)
    meta = pd.DataFrame(
        np.column_stack([types, 240 * ones, clocks, clocks + 480, 4 * ones, ones, ones, 0 * ones]),
        columns=st.INFO,
    )
    reports = pd.DataFrame(
        {
            "services": 4 * ones,
            "servers": ones,
            "clients": ones,
            "local_matches": ones,
            "edge_matches": ones,
            "non_nested_edges": 0 * ones,
        }
    )
    np.savez_compressed(
        tmp_path / "index.npz",
        meta=meta.to_numpy(),
        methods=st.METHODS,
        fields=list(reports),
        reports=reports.to_numpy(),
    )
    x = st.Case(None, None, np.array([False, True, False, False]), 1, 240)
    for k, (_, cal, test) in st.split(meta).items():
        s = np.zeros((len(st.METHODS), len(st.CLOCK), 4))
        s[:, st.CLOCK >= 250, 1] = 1
        stats = st.sufficient([x] * n, cal, test, [s] * (len(cal) + len(test)))
        np.savez_compressed(tmp_path / (k + ".npz"), **stats)
    report = st.rebuild(tmp_path)
    table = report["results"]["group"]["0.1"]
    assert table["summary"]["own"]["D"]["timely"] == n
    assert table["summary"]["common"]["uniform"]["yield1"] == 0.25
    assert table["summary"]["own"]["D"]["median_s"] == 20
    assert table["paired"]["own-D-minus-F"]["delta"] == 0.0


def test_short_recording_stays_in_denominator_without_credit_or_training():
    n = 125
    meta = pd.DataFrame(
        {
            "type": np.arange(n) % 10,
            "offset": 240,
            "start": 600 * np.arange(n),
            "end": 600 * np.arange(n) + 480,
            "targets": 1,
        }
    )
    meta.loc[0, ["offset", "end"]] = [60, 120]
    held = 0
    for key, (train, cal, test) in st.split(meta).items():
        assert 0 not in train and 0 not in cal
        held += int(0 in test and key.startswith("group"))
    assert held == 1
    # Even perfect synthetic scores after the last observed bin cannot earn credit.
    m = len(st.METHODS)
    _, out = st.observations(
        meta.loc[[0]],
        {
            "reference": np.zeros((50, m)),
            "paths": np.ones((1, m, len(st.CLOCK) - 1)),
            "credit": np.ones((1, m + 1, len(st.CLOCK), 3)),
        },
        0.1,
    )
    assert len(out) == 3 * m + 2
    assert not out[["timely", "early", "issued", "yield1", "yield3", "exact_pair"]].to_numpy().any()
