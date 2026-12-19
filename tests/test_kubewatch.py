from io import BytesIO
from zipfile import ZipFile

import numpy as np
import pytest

from kernsight import kubewatch as kw


def test_clock_resets_and_interruptions_are_distinct():
    t = np.array([5, 15, 25, 25 + 3610, 5, 15], dtype=np.uint64)
    before, after = kw.sections(t)
    assert before.tolist() == [0, 1, 2, 3] and after.tolist() == [4, 5]
    assert [x.tolist() for x in kw.contiguous(t[before])] == [[0, 1, 2], [3]]
    with pytest.raises(ValueError, match="Nonmonotone"):
        kw.contiguous(t)
    with pytest.raises(ValueError, match="duplicated"):
        kw.sections([5, 15, 15])


def test_kpi_causality_warmup_and_missing_observations():
    x = np.random.default_rng(1).normal(size=(500, 4))
    x[:20, 0] = np.nan
    x[85:91, 1] = np.inf
    full = kw.features(x)
    for name, prefix in kw.features(x[:155]).items():
        np.testing.assert_equal(prefix, full[name][:155])
        assert np.isneginf(prefix[: kw.WARM]).all()
        assert np.isneginf(prefix[85:91, 1]).all()
        assert np.isfinite(prefix[91:]).all()
    assert all(np.isneginf(v).all() for v in kw.features(x[: kw.WARM]).values())


def test_sustained_evidence_uses_same_channel_and_direction():
    x = np.zeros((60, 3))
    x[42:] = [1, -1, 0]
    x[42:45, 2] = [1, -2, 2]
    v = kw.features(x)
    np.testing.assert_allclose(v["latest"][42], 10)
    assert v["sustained"][42:44].sum() == 0
    np.testing.assert_allclose(v["sustained"][44], [10 / 6, 10 / 6, 0])


def test_forecast_restarts_at_each_gap_and_uses_no_labels():
    t = np.arange(100) * 10
    t[50:] += 3600
    policy = {
        "thresholds": {m: {str(a): 1 for a in kw.ALPHAS} for m in kw.METHODS},
        "scales": {"latest": 1, "sustained": 1},
    }
    y = np.zeros((100, 2))
    y[[40, 43, 55, 90]] = 30, 30
    left, right = list(kw.predict(t, y, policy))
    for index, pred in (left, right):
        assert len(index) == 50
        alarms, winners = pred["latest", 0.1]
        assert alarms.tolist() == [40]
        assert winners.tolist() == [[True, True]]


def test_events_credit_active_kpi_at_first_alarm():
    labels = np.zeros((10, 3), dtype=int)
    labels[1:4, 0] = 1
    labels[4:6, 1] = 1
    labels[8:, 2] = 1
    starts, ends = kw.events(labels)
    assert starts.tolist() == [1, 8] and ends.tolist() == [5, 9]
    h = np.array([0, 4, 5, 7])
    winners = np.array([[1, 1, 0], [0, 1, 1], [0, 1, 0], [0, 0, 1]], dtype=bool)
    result = kw.evaluate(labels, (h, winners))
    assert result.detected.tolist() == [True, False]
    assert result.delay[0] == 30
    assert result.flag.tolist() == [0.5, 0]
    assert result.uniform.tolist() == [1 / 3, 0]
    assert not kw.evaluate(labels, (h[:0], winners[:0])).detected.any()
    assert kw.evaluate(labels * 0, (h, winners)).empty
    with pytest.raises(ValueError, match="alert"):
        kw.evaluate(labels, (h, winners & False))


def test_fit_uses_disjoint_archival_halves():
    n = kw.WARM + kw.BLOCK * 20
    train = np.arange(2 * n)[:, None] * [10, 0, 0]
    t = kw.fit(train)
    assert t["blocks"] == {m: 20 for m in kw.METHODS}
    assert t["thresholds"]["latest"]["0.1"] == 0
    train[n + 45 :: kw.BLOCK, 1] = 2
    second = kw.fit(train)
    assert second["scales"] == t["scales"]
    assert second["thresholds"]["latest"]["0.1"] > 0
    with pytest.raises(ValueError, match="Insufficient"):
        kw.fit(train[:100])


@pytest.mark.parametrize("positive", [True, False])
def test_archive_summary_and_coverage(tmp_path, positive):
    train = np.arange(8000)[:, None] * [10, 0, 0]
    test = np.arange(8000, 8100)[:, None] * [10, 0, 0]
    test[60, 1] = 15
    flags = (test[:, 1:] > 0) & positive
    with ZipFile(tmp_path / "fixture.zip", "w") as z:
        for title, arr in (("train", train), ("test", test), ("test_labels", flags)):
            b = BytesIO()
            np.save(b, arr)
            z.writestr("kpi_" + title + ".npy", b.getvalue())
    _, events, series = kw.study(tmp_path, "fixture")
    report = kw.reduce_events(events, series)["fixture"]["0.1"]["latest"]
    assert report["alerts"] == 1
    assert report["hits"] == report["n"] == int(positive)
    assert report["yield1"] == (1 if positive else None)
    assert report["false_per_day"] == pytest.approx(0 if positive else 86.4)
    with pytest.raises(ValueError, match="incomplete"):
        kw.reduce_events(events, series.iloc[1:])
    if positive:
        with pytest.raises(ValueError, match="Mismatched"):
            kw.reduce_events(events.iloc[1:], series)


def test_simple_controls_use_right_boundary_and_separate_forecast():
    y = np.arange(42.0)[:, None]
    h = kw.features(y)
    assert h["variance"][36, 0] == pytest.approx(np.var(y[1:37]))
    assert h["last"][36, 0] == pytest.approx((y[36, 0] - y[:36].mean()) ** 2)
    pulse = np.zeros_like(y)
    pulse[38] = 8
    before = kw.features(pulse)
    assert before["variance"][37, 0] == before["last"][37, 0] == 0.0
    assert before["last"][38, 0] == 64.0
