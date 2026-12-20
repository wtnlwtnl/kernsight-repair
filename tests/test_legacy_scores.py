"""Differential checks against the retained AMTrace inference routines."""

import importlib.util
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
