"""Checks against the array implementation used in f119b64 and the bare ZIP."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from kernsight import experiment, jobs
from scripts import lab_cost, lab_pack

ROOT = Path(__file__).resolve().parents[1]


def reference(layout, history):
    # Fixed-count expression from the previous implementation, computed as arrays.
    x = np.array(history, dtype=float)
    warm = x[:16]
    baseline = np.median(warm, axis=0)
    ratios = np.column_stack([x.sum(axis=1) / baseline.sum(), x / baseline])
    train = ratios[:16]
    cutoff = np.maximum(
        np.r_[1.25, np.full(len(layout.stages), 1.5)],
        1 + 4 * 1.4826 * np.median(abs(train - np.median(train, axis=0)), axis=0),
    )
    high = ratios[16:] / cutoff > 1
    indices = np.flatnonzero(np.any(high[:-1] & high[1:], axis=1))
    if not len(indices):
        return len(x), None
    pos = int(indices[0]) + 18
    rows = x[pos - 2 : pos]
    total = rows.sum(axis=1)
    deficit = np.maximum(0.20 * total, total - 1.50 * baseline.sum())
    projection = ((rows - baseline) / deficit[:, None]).min(axis=0)
    weight = dict(zip(layout.stages, projection.tolist(), strict=True))
    scores = [sum(weight[s] for s in members) for _, members in layout.sites]
    rank = sorted(range(len(scores)), key=lambda i: -scores[i])[:3]
    return pos, {
        "position": pos,
        "trigger_ns": list(history[pos - 1]),
        "limits_ns": (1.5 * baseline).tolist(),
        "projection": weight,
        "ranked": [layout.sites[i][0] for i in rank],
        "order": rank,
    }


@pytest.mark.parametrize("d", [2, 3, 4, 7, 8, 16, 31, 64])
def test_legacy_onset(d):
    assert jobs.WARM == experiment.WARM == 16
    rng = np.random.default_rng(4200 + d)
    stages = tuple(f"q{j}" for j in range(d))
    n = min(4, d)
    plan = experiment.Layout(stages, tuple((f"a{j}", stages[j::n]) for j in range(n)))
    for t in range(128):
        sample = rng.integers(1, 100000001, size=(33, d))
        if t % 4 == 0:
            sample[:] = [100] * d
            sample[16:19] = [125] * d
            sample[19, 0] = 150
            sample[20:23, 0] = 151
        elif t % 4 == 1:
            sample[22:25, d // 2] *= 20
        elif t % 4 == 2:
            sample[16:] = sample[0] // 100 + 1
        trace = sample.tolist()
        prefix, alarm = experiment._onset(plan, iter(trace))
        count, prev = reference(plan, trace)
        assert prefix == trace[:count]
        assert alarm == prev


def test_zip_readonly_and_isolated(tmp_path):
    lab_pack.check(lab_pack.DEFAULT)
    for name, options in (("receipt", []), ("ordered", ["--ordered"])):
        frozen = json.loads((ROOT / f"examples/lab/{name}.json").read_text())
        previous = list(experiment.recommend(frozen, ["returns"]) or ())
        cmd = [
            sys.executable,
            "-I",
            "-S",
            str(lab_pack.DEFAULT),
            "sample",
            *options,
            "--protect",
            "returns",
        ]
        assert json.loads(subprocess.check_output(cmd, cwd=tmp_path))["suggested_edits"] == previous
    assert not list(tmp_path.iterdir())


def test_balanced_cost_schedule():
    plan = lab_cost.schedule()
    assert len(plan) == 36 and len(set(plan)) == 18
    for job in lab_cost.TASKS:
        rows = [p for t, p in plan if t == job]
        assert len(rows) == 12 and len(set(rows)) == 6
        for order in set(rows):
            assert sorted(order) == sorted(lab_cost.VARIANTS) and rows.count(order) == 2


def test_balanced_rank_schedule():
    from scripts import rank_live

    rows = rank_live.schedule()
    assert [i for i, _ in rows] == list(range(864001, 864121))
    orders = [row for _, row in rows]
    assert len(set(orders)) == 6
    for row in set(orders):
        assert set(row) == {"two", "three", "rank"}
        assert orders.count(row) == 20


def test_silence_and_pre_change_are_separate():
    from kernsight import index_demo
    from scripts import rank_live

    for mode in ("rank", "two", "three"):
        for changed in (False, True):
            trace = [[100] * 4] * 36
            if changed:
                trace[18:24] = [[600] * 4] * 6
            r = experiment.run(
                index_demo.LAYOUT,
                trace,
                None,
                None,
                seed=443,
                prune=True,
                available=lambda: False,
                detector=mode,
            )
            summary = {
                "status": r["status"],
                "request": (r["alarm"] or {}).get("position"),
                "ranked": (r["alarm"] or {}).get("ranked", []),
                "decision_executions": 0,
                "scope": None,
                "protected": ["returns"],
                "radius_bp": 0,
                "suggested_edits": [],
                "disposable_check": "interrupted_before_change" if changed else "no_recommendation",
                "binding_restored": True,
            }
            obs = rank_live.classify(443, mode, r, summary)
            assert not obs["success"] and obs["early"] == changed and obs["silent"] != changed
            with pytest.raises(ValueError):
                rank_live.classify(443, mode, r, {**summary, "disposable_check": "validated"})
