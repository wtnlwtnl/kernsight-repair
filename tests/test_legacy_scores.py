"""Differential checks against the retained AMTrace inference routines."""

import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

MODELS = Path(__file__).resolve().parents[1] / "runtime" / "models"


def _read_module(file):
    path = MODELS / file
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ranker = _read_module("SecondModule/pyrca_rca/scripts/rerank_pyrca_outputs.py")


def _records():
    rows = [
        {
            "root_metric": "ipc",
            "candidate_metrics": "cpi|z_ipc|ipc|z_cpi",
            "pyrca_raw_top_metrics": "outside|z_ipc",
            "root_type": "alias",
        },
        {"root_metric": "a", "features_used": "c|b|a", "root_type": "A"},
        {
            "root_metric": "b",
            "features_used": "b|a|c",
            "status": "skipped",
            "skip_reason": "missing",
        },
        {"root_metric": "z_mpki", "features_used": "a", "root_type": "missing"},
    ]
    result = ranker._prepare_records(pd.DataFrame(rows))
    result[1]["fallback_rank"] = {}  # lexical tertiary order
    rng = np.random.default_rng(278)
    for i in range(51):
        metrics = list("abcdefghijk")[: int(rng.integers(1, 12))]
        root = rng.choice(list("abcdefghijkl")).item()
        rng.shuffle(metrics)
        signals = {
            name: dict(
                zip(
                    metrics,
                    rng.choice(
                        [0.0, 0.1, 0.5, 1.0, math.nextafter(0.5, 1.0)], size=len(metrics)
                    ).tolist(),
                    strict=True,
                )
            )
            for name in ranker.SIGNALS
        }
        result.append(
            dict(
                result[0],
                root_type=str(i % 6),
                candidates=metrics,
                root_metric=root,
                fallback_rank={key: i % 2 for i, key in enumerate(metrics)},
                signal_scores=signals,
            )
        )
    return result


@pytest.mark.parametrize("top_k", [1, 3, 5, 7, 99])
def test_validation_grid_including_ties(top_k):
    records = _records()
    assert ranker._validation_batch(records, top_k)
    step = 0.1 if top_k == 5 else 0.25
    assert ranker._tune_weights(records, step, top_k) == ranker._tune_weights(
        records, step, top_k, reference=True
    )


def test_ranker_fallbacks():
    r = _records()[0]
    special = dict(r, signal_scores={**r["signal_scores"], "raw": {"cpi": math.nan}})
    assert ranker._validation_batch([special], 1) is None
    assert ranker._validation_batch([r], 0) is None
    for records in (
        [],
        [dict(r, status="skip")],
        [dict(r, candidates=[])],
        [dict(r, candidates=["cpi", "cpi"])],
        [dict(r, candidates=["z_cpi"])],
        [dict(r, candidates=[str(i) for i in range(129)])],
    ):
        assert ranker._validation_batch(records, 2) is None
        assert ranker._tune_weights(records, 0.5, 2) == ranker._tune_weights(
            records, 0.5, 2, reference=True
        )


windows = _read_module("kernsight_rca/windows.py")
lagged = _read_module("ThirdModule/aerca_rca/scripts/run_aerca_from_second_module.py")


def _second():
    pytest.importorskip("pyrca")
    return _read_module("SecondModule/pyrca_rca/scripts/run_pyrca_amtrace.py")


def _samples():
    rng = np.random.default_rng(1147)
    for i in range(1, 33):
        n = i * 2 + 6
        df = pd.DataFrame(
            {
                "t_window": np.arange(n),
                "cpi": rng.normal(size=n),
                "ipc": rng.normal(size=n) * 1e-11,
                "z_mpki": (np.arange(n) % 4).astype("int64"),
                "lost": np.zeros(n),
                "constant": np.where(np.arange(n) < i, 1.0, 4.0),
                "freq_ratio_low": np.where(np.arange(n) == 0, 4.0, 1.0),
                "discrete": rng.choice([0.0, -0.0, 2.0, -4.0, 0.5], size=n),
            }
        )
        yield df.iloc[:i], df.iloc[i:]
        if i % 3 == 0:
            df.loc[i + 1, "t_window"] = i
            yield df.iloc[:i], df.iloc[i:]
            yield df.iloc[:i], df.iloc[i:][::-1]
        if i % 4 == 0:
            df.loc[i - 1, "cpi"] = np.inf
            df.loc[n - 1, "ipc"] = np.nan
            df["text"] = ["3", "?"] * (n // 2)
            yield df.iloc[:i], df.iloc[i:]


@pytest.mark.parametrize(
    "node",
    [
        [0, 1, 2, 2, 3, 4, 6, 8],
        [1.0, 2.0, 2.0, 2.0, 3.5],
        [],
        [1, 2, 1],
        [4, 2, 9],
        [1, np.nan, 2],
        [np.inf, 3],
        [2**54, 2**54 + 1],
    ],
)
def test_legacy_normal_and_abnormal_intervals(node):
    df = pd.DataFrame({"t_window": node, "other": list(range(len(node)))}).set_index("other")
    times = windows.ordered_times(df)
    if len(node) == 8:
        assert times is not None
    elif len(node) == 3 or len(node) == 2:
        assert times is None
    for start, end in [
        (2.0, 3.0),
        (2.0, 2.0),
        (-1.0, 2.0),
        (12.0, 40.0),
        (8.0, 6.0),
        (2.3, 4.0),
        (np.nan, 6.0),
    ]:
        for minimum in (0, 1, 3, 10):
            fast = windows.select_windows(df, start, end, 1.0, minimum, times)
            slow = windows.select_windows(df, start, end, 1.0, minimum)
            for x, y in zip(fast, slow, strict=True):
                pd.testing.assert_frame_equal(x, y, check_exact=True)


@pytest.mark.parametrize("which", ["lagged", "second"])
def test_legacy_cleaning_parity(which):
    clean = lagged._fill_with_normal_stats if which == "lagged" else _second()._clean_feature_frames
    fast_count = 0
    for a, b in _samples():
        if windows.finite_frames(a, b) is not None:
            fast_count += 1
        for x, y in zip(clean(a, b), clean(a, b, reference=True), strict=True):
            pd.testing.assert_frame_equal(x, y, check_exact=True)
    assert fast_count >= 31
    for dtype in ("float32", "Int64", "uint64", "object"):
        x = pd.DataFrame({"a": pd.Series([1, 2], dtype=dtype)})
        assert windows.finite_frames(x, x) is None


def test_joint_median_signals_agree_exactly():
    second = _second()
    for a, b in _samples():
        keys = list(a.columns[1:])
        for threshold in (0.0, 2.5):
            args = (a, b, keys, threshold)
            assert second._event_signals(*args) == second._event_signals(*args, reference=True)
    ones = pd.DataFrame({"large": [2**53, 2**53 + 1], "present": [1, 3]})
    assert windows.finite_matrix(ones) is None
    args = (ones, ones, ["large", "present", "missing"], 1.0)
    assert second._event_signals(*args) == second._event_signals(*args, reference=True)


def test_paired_timing_schedule_and_failure(monkeypatch):
    from importlib import import_module

    monkeypatch.syspath_prepend(str(MODELS.parents[1] / "scripts"))
    pairs = import_module("legacy_pairs")
    for name in pairs.KERNELS:
        extra, groups = pairs.schedule(name, 6677)
        assert len({x for g, _ in groups for x in g}) == 3072
        assert all(extra not in g and len(g) == 192 for g, _ in groups)
        assert {v for _, v in groups} == {True, False}
        assert (extra, groups) == pairs.schedule(name, 6677)
        rows = [
            {
                "index": i,
                "reference_first": old,
                "sample": pairs.digest(group),
                "reference": {"wall_ns": 100, "cpu_ns": 10, "output": "a"},
                "current": {"wall_ns": 50, "cpu_ns": 5, "output": "a"},
            }
            for i, (group, old) in enumerate(groups)
        ]
        log = {"records": 6677, "pairs": rows}
        assert pairs.summary(name, log)["cpu_ratio"] == 2
        rows[0]["current"]["output"] = "b"
        with pytest.raises(ValueError):
            pairs.summary(name, log)
    with pytest.raises(ValueError):
        pairs.block(lambda idx, reference: [reference], [2], True)


def test_csv_and_summary_checks(monkeypatch, tmp_path):
    from importlib import import_module

    monkeypatch.syspath_prepend(str(MODELS.parents[1] / "scripts"))
    speed = import_module("legacy_speed")
    a, b = tmp_path / "a", tmp_path / "b"
    for i, p in enumerate((a, b)):
        p.mkdir()
        (p / "r.csv").write_text("v\n0.1\n")
        (p / "s.json").write_text(json.dumps({"runtime_seconds": i, "score": 1}))
    assert speed.compare(a, b, [])["csv"]["r.csv"]["rows"] == 1
    (b / "r.csv").write_text("v\n0.10\n")
    with pytest.raises(ValueError, match="Bytes"):
        speed.compare(a, b, [])
    (b / "r.csv").write_bytes((a / "r.csv").read_bytes())
    (b / "s.json").write_text('{"score":0}')
    with pytest.raises(ValueError, match="Summary"):
        speed.compare(a, b, [])


def test_archive_parts_require_identical_byte_streams(monkeypatch, tmp_path):
    from importlib import import_module

    monkeypatch.syspath_prepend(str(MODELS.parents[1] / "scripts"))
    speed = import_module("legacy_speed")
    monkeypatch.setattr(speed, "RUNTIME", tmp_path)
    out = tmp_path / "OS-dataset" / "AMTrace-v2 Complex" / "output"
    out.mkdir(parents=True)
    p = out / "amtrace_kernel_metrics_1min_audited.csv.gz"
    p.write_bytes(b"abcdef")
    left, right = out / (p.name + ".part-0000"), out / (p.name + ".part-0001")
    left.write_bytes(b"ab")
    right.write_bytes(b"cdef")

    def doc(*paths):
        return {"inputs": {"metrics_parts": [str(x) for x in paths]}}

    a, b = doc(left, right), doc(p)
    proof = speed.compare_layouts(a, b)
    assert a == b and len(proof["reference"]["parts"]) == 2
    with pytest.raises(ValueError, match="Different"):
        speed.compare_layouts(doc(right, left), doc(p))
    with pytest.raises(ValueError, match="Unexpected"):
        speed.compare_layouts(doc(tmp_path / "x"), doc(p))
