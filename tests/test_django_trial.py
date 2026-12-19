from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import django_trial as t

    return t


def flags(t):
    items = []
    for k in t.d.MANIFEST["cases"]:
        for i in range(k["alerts"]):
            items.append(
                {
                    "revision_hi": k["revision_hi"],
                    "test": k["test"],
                    "machine": f"stub-{i}",
                    "python": "3.9",
                    "old": {"number": 19, "driver": "a", "repeat": 5, "median_s": 1, "fit_s": 1},
                    "new": {"number": 1, "driver": "a", "repeat": 5, "median_s": 3, "fit_s": 3},
                }
            )
    return t.d.check(sorted(items, key=t.d.key))


def fake_stream(t, case, seed):
    # Counterfactual timings only for a unit test. n, not software, changes latency.
    _, req = t.requests(case, seed)
    return [[cmd, 1000 * cmd[-1] + 10000] for cmd in req]


def fake_panel(t):
    return {"outputs": {key: {name: ["a" * 64] * 2 for name in t.d.METHODS} for key in t.SIDES}}


def test_behavior_veto_uses_all_methods_and_repeat_stability(trial):
    panel = fake_panel(trial)
    assert trial.guard(panel)["compatible"]
    a, b, c = trial.d.METHODS[:3]
    panel["outputs"]["new"][a] = ["b" * 64] * 2
    panel["outputs"]["new"][b][0] = "b" * 64
    panel["outputs"]["old"][c] = {"error": "ValueError"}
    assert trial.guard(panel) == {
        "compatible": False,
        "different": [a],
        "missing": [b, c],
        "agree": 20,
    }
    del panel["outputs"]["old"][c]
    with pytest.raises(ValueError, match="Incomplete"):
        trial.guard(panel)


def test_no_other_actions_or_truncated_records(trial):
    case = flags(trial)[-1]
    rows = fake_stream(trial, case, 19)
    one = trial.replay(case, 19, rows, False)
    assert one["methods"]["joint"]["retained"] == trial.batching.N
    assert len(one["curve"]) == len(trial.GRID)
    assert one["curve"][0]["old"] == one["curve"][0]["new"]
    with pytest.raises(ValueError, match="Incomplete"):
        trial.replay(case, 19, rows[:-1], False)
    row = copy.deepcopy(rows)
    row[80][0][3] = "x"
    with pytest.raises(ValueError, match="changed"):
        trial.replay(case, 19, row, False)
    row = rows[:60]
    row[-1][-1] = {"error": "NotExecutable"}
    assert trial.replay(case, 19, row, False)["failed"] == "NotExecutable"


def test_offline_replay_recovers_exposures_and_separate_driver_counts(trial, tmp_path):
    t = trial
    cases = flags(t)
    env = {
        "python": "3.12.14",
        "dependencies": dict(line.split("==") for line in t.d.LOCK.read_text().splitlines()),
    }
    data = {
        "version": t.version(),
        "flags": cases,
        "environment": env,
        "benchmark": {"digest": "b" * 64},
        "intervals": [],
    }
    for high, seed, units in t.sequence(cases):
        data["intervals"].append(
            {
                "revision_hi": high,
                "guard_seed": seed,
                "panel": fake_panel(t),
                "sources": {k: {"files": 1, "digest": "a" * 64} for k in t.SIDES},
                "units": [{"index": i, "entries": fake_stream(t, cases[i], s)} for i, s in units],
            }
        )
    path = tmp_path / "archive.json.gz"
    t.save(path, data)
    result = t.rebuild(t.read(path))
    assert json.loads(json.dumps(result)) == result
    totals = result["summary"]
    assert totals["jumps"] == 45 and totals["unique"] == 36
    assert totals["eligible_unique"] == 36
    assert totals["methods"]["joint"]["confirmed"] == {"count": 45}
    assert totals["methods"]["bundle"]["excess"] == 45
    assert totals["methods"]["code"]["confirmed"] == {"none": 45}
    assert totals["agreement"] == 345
    data["intervals"][0]["guard_seed"] += 1
    with pytest.raises(ValueError, match="interval"):
        t.rebuild(data)
