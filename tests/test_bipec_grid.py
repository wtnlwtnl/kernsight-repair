"""Check the isolated PELT adaptation and exact replay binding."""

import json
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest


@pytest.fixture
def grid(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("bipec_grid_trial")


def test_module_scoped_jump(grid):
    ref = import_module("bipec_grid_child")

    def model(model, *, jump=5):
        return model, jump

    package = SimpleNamespace(Pelt=model)
    module = SimpleNamespace(rpt=package)
    ref.refine(module)
    assert module.rpt.Pelt(model="rbf") == ("rbf", 1)
    assert package.Pelt(model="rbf") == ("rbf", 5)
    with pytest.raises(ValueError, match="resolution"):
        ref.refine(module)


def test_strict_positions_and_two_penalties(grid):
    x = np.arange(1, 38, dtype=float)[:, None]
    key = ["short", "id"]
    result = {"calls": 1, "errors": [], "constant": 0, "ns": 3, "points": [[35, 0, [24]]]}
    row = {"key": key, "response": {k: result for k in grid.TAGS}}
    grid.validate(key, x, [35], row)
    with pytest.raises(ValueError):
        grid.validate(["first", "id"], x, [35], row)
    with pytest.raises(ValueError):
        grid.validate(key, x, [36], row)
    del row["response"]["5"]
    with pytest.raises(ValueError):
        grid.validate(key, x, [35], row)


def test_cpu_and_version_pin_without_installed_bipec(grid, tmp_path, monkeypatch):
    monkeypatch.setattr(grid, "identity", lambda p: {})
    bi = grid.bi
    old = bi.WORKER
    shared = bi.identity()
    del shared[old.name]
    shared[grid.CHILD.name] = bi.sha(grid.CHILD)
    process = {
        "code": shared,
        "cpu": [1],
        "implementation": json.loads(bi.MANIFEST.read_text()),
        "python": "3.10.1",
    }
    header = {"process": process, "files": {}, "penalties": [10, 5], "jump": 1}
    grid.check(tmp_path, header)
    process["cpu"] = [1, 2]
    with pytest.raises(ValueError):
        grid.check(tmp_path, header)
    assert bi.WORKER == old


def test_forwards_only_the_short_and_first_requests(grid, monkeypatch):
    row = {
        "id": "abc",
        "values": list(range(1, 413)),
        "metric": "ops_per_sec",
        "percent_change": -2,
    }
    monkeypatch.setattr(grid.bi, "questions", lambda x: iter(()))
    monkeypatch.setattr(grid.mongo.cohort, "load", lambda p: [row])
    requests = list(grid.requests(Path(".")))
    assert [k for k, x, p in requests] == [["short", "abc"], ["first", "abc"]]
    assert [x.shape for k, x, p in requests] == [(36, 1)] * 2
    assert requests[0][2] == [35] and requests[1][2] == list(range(16, 36))
    assert requests[0][1][0, 0] < requests[0][1][-1, 0]
    assert requests[1][1][0, 0] > requests[1][1][-1, 0]


def test_closest_and_signed_first_arrival(grid):
    study = import_module("bipec_grid_study")
    assert study.nearest({"points": []}) is None
    assert study.nearest({"points": [[35, 0, [8, 26]]]}) == 2
    assert study.nearest({"points": [[35, 0, [6, 24, 34]]]}) == 0
    rows = [
        {"arrival": {"dense": at}, "commit": k, "positive": y}
        for k, y, at in [("a", True, 24), ("a", True, 22), ("b", True, 30), ("a", False, None)]
    ]
    ans = study.agreement(rows, "dense")
    assert ans["all"] == {"total": 4, "early": 1, "timely": 2, "silent": 1, "median": 3}
    assert ans["agreement"]["confirmed_rate"] == 0.75
    assert ans["agreement"]["dismissed_rate"] == 0


def test_paired_action_comparison_uses_both_references(grid):
    study = import_module("bipec_grid_study")

    def algorithm(active):
        if not active:
            return {"at": None, "rank": []}
        return {
            "at": 24,
            "rank": [2, 1, 0],
            "held": {"boundary": True},
            "issued": {"boundary": True},
        }

    observations = [
        {
            "switch": 24,
            "algorithms": {
                method: algorithm(active)
                for method, active in zip(study.METHODS, pattern, strict=True)
            },
        }
        for pattern in [(True, False, True), (False, True, True), (True, False, False)]
    ]
    out = study.contrasts(observations)
    assert out["dense"]["gained_previous"] == 1
    assert out["dense"]["lost_previous"] == 2
    assert out["lower"]["gain"] == 1 and out["lower"]["loss"] == 1
    assert out["lower"]["gained_previous"] == 1 and out["lower"]["lost_previous"] == 0
    assert out["published"]["gained_previous"] == out["published"]["lost_previous"] == 0
