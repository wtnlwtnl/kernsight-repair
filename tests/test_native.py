"""Schema fixtures only. These measurements are never reported as real benchmarks."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from kernsight import dejavu, native


def fixture(folder):
    rng = np.random.default_rng(1)
    rows = []
    events = []
    splits = []
    for split in native.SPLITS:
        for host in ("021", "022"):
            data = rng.normal(10, 0.1, (60, 2))
            for j, idx in enumerate((14, 32, 46)):
                r = j % 2
                data[idx : idx + 4, r] += 18
                events.append(
                    {
                        "event_id": str(len(events)),
                        "native_split": split,
                        "host_id": host,
                        "strict_event_usable": 1,
                        "start_time": (len(splits) + idx) * 15,
                        "end_time": (len(splits) + idx + 3) * 15,
                        "root_metric": ["cpu", "ram"][r],
                    }
                )
            for a, b in data:
                rows.append(
                    {
                        "t_window": len(splits) * 15,
                        "host_id": host,
                        "cycles": a,
                        "rss": b,
                        "is_anomaly": 1,
                        "event_id": "unavailable",
                    }
                )
                splits.append(
                    {
                        "row_id": len(splits),
                        "native_split": split,
                        "usable_for_first_module_train": int(split == "native_train"),
                    }
                )
    pd.DataFrame(rows).to_csv(folder / "multiview_metrics_15s.csv.gz", index=False)
    pd.DataFrame(splits).to_csv(folder / "row_split_v3_native.csv", index=False)
    pd.DataFrame(events).to_csv(folder / "event_split_v3_native.csv", index=False)
    pd.DataFrame(
        {"root_metric": ["cpu", "ram"], "primary_clean_feature": ["cycles", "rss"]}
    ).to_csv(folder / "root_metric_feature_map.csv", index=False)
    (folder / "model_feature_columns_strict.txt").write_text("cycles\nrss\n")


def test_real_layout_and_label_isolation(tmp_path):
    from threadpoolctl import threadpool_limits

    fixture(tmp_path)
    st, audit, _, _ = native.load(tmp_path)
    assert st.segment.max() == 8 and audit["hosts"] == 2
    assert set(st.roots) == {"cpu", "ram"}
    assert np.all(st.feature[np.r_[True, np.diff(st.segment) > 0], :, 1:] == 0.0)
    path = tmp_path / "multiview_metrics_15s.csv.gz"
    df = pd.read_csv(path, dtype={"host_id": str})
    df["is_anomaly"] = 0
    df["event_id"] = "misleading"
    df.to_csv(path, index=False)
    np.testing.assert_array_equal(st.feature, native.load(tmp_path)[0].feature)
    with threadpool_limits(limits=1):
        result = native.run(tmp_path, tmp_path / "out")
    assert result["methods"]["multi"]["native_test"]["events"] == 6
    assert result["methods"]["one"]["v3_mixed_holdout_stress"]["events"] == 6


def test_forbidden_and_invalid_assignments(tmp_path):
    fixture(tmp_path)
    path = tmp_path / "model_feature_columns_strict.txt"
    for key in (
        "root_metric",
        "cycles_z",
        "fault_type",
        "is_anomaly",
        "Native_split",
        "label_quality",
        "event_id",
    ):
        path.write_text(key + "\n")
        with pytest.raises(ValueError):
            native.whitelist(path)
    path.write_text("cycles\nrss\n")
    filename = tmp_path / "row_split_v3_native.csv"
    splits = pd.read_csv(filename)
    splits.loc[splits.native_split == "native_test", "usable_for_first_module_train"] = 1
    splits.to_csv(filename, index=False)
    with pytest.raises(ValueError, match="training flag"):
        native.load(tmp_path)


def test_prefix_chunking_and_gaps():
    rng = np.random.default_rng(5)
    raw = rng.normal(size=(1300, 2))
    raw[850:1100, 1] = np.nan
    seg = np.r_[np.ones(1150), np.zeros(150)]
    a = dejavu.matrix(raw, {"one": [0, 1]}, seg)
    changed = raw.copy()
    changed[1123:] = 0
    b = dejavu.matrix(changed, {"one": [0, 1]}, seg)
    np.testing.assert_array_equal(a[:1123], b[:1123])
    np.testing.assert_allclose(a[:1150, 0, :], dejavu.features(raw[:1150]), rtol=2e-4, atol=1e-4)
    np.testing.assert_allclose(a[1150:, 0, :], dejavu.features(raw[1150:]))
