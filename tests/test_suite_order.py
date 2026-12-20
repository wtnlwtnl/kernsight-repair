from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("suite_order_trial")


class Fake:
    def __init__(self):
        self.order = []

    def block(self, tasks, size, t, pins, timed):
        self.order.append((t, pins, timed))
        return [
            t,
            pins,
            [[20 if timed else 0] * len(tasks) for _ in pins],
            [[True] * len(tasks) for _ in pins],
        ]


@pytest.fixture
def sample(trial):
    s = trial.base.cases()[0]
    engine = Fake()
    doc = trial.execute(s, engine)
    for item in doc["periods"]:
        item["wall"] = 10**9
    return s, doc


def test_matched(trial, sample):
    s, doc = sample
    log, guard, invalid, wall = trial.parse(s, doc)
    assert sum(len(r["records"]) for r in doc["periods"]) == 19 + 76 + 256 + 4
    assert len(log["held"]) == 64 and log["shared"] == log["separate"]
    assert invalid == 0 and all(guard.values()) and len(wall) == 4
    assert {tuple(trial.periods(c)) for c in trial.base.cases()} == {
        trial.ORDERS,
        trial.ORDERS[::-1],
    }
    assert not {x.token for x in log["shared"]} & {t for _, _, t, _, _ in trial.base.schedule(s)}


@pytest.mark.parametrize(
    "case", ["order", "partial", "swapped", "wall", "control", "bad_time", "end", "extra"]
)
def test_veto(trial, sample, case):
    s, d = sample
    item = next(p for p in d["periods"] if p["name"] == "shared")
    x = item["records"][0]
    if case == "order":
        x[1].reverse()
    if case == "partial":
        item["records"].pop()
    if case == "swapped":
        d["periods"][:2] = d["periods"][1::-1]
    if case == "wall":
        item["wall"] = 1
    if case == "control":
        x[3][x[1].index(0)][0] = False
    if case == "bad_time":
        x[2][0][1] = 0
    if case == "end":
        d["periods"][-1]["records"][1][2][0][1] = 1
    if case == "extra":
        item["records"].append(x)
    with pytest.raises(ValueError):
        trial.parse(s, d)


def test_boundary_fail(trial, sample):
    s, d = sample
    x = d["periods"][-1]["records"][0]
    x[3][x[1].index(trial.base.BINDING[3])][7] = False
    _, guard, invalid, _ = trial.parse(s, d)
    assert guard == {0: True, 1: True, 2: True, 3: False} and invalid == 1


def test_contrast_includes_inactive_directions(trial):
    study = import_module("suite_order_study")
    inactive = {"mask": 0}
    successful = {"mask": 3, "anchor_supported": True, "maps": {"boundary": {"supported": True}}}
    rows = [
        {"shared": inactive, "separate": successful},
        {"shared": successful, "separate": successful},
        {
            "shared": successful,
            "separate": {**successful, "maps": {"boundary": {"supported": False}}},
        },
    ]
    comp = study.contrast(rows, 64)
    assert comp["both"] == 1 and comp["neither"] == 61
    assert comp["improved"] == comp["worsened"] == 1
    assert study.contrast(rows, 64, True)["both"] == 2
    assert study.contrast([], 16)["two_sided"] == 1
    with pytest.raises(ValueError):
        study.contrast(rows, 1)


def test_confirmation_split_and_full_support(trial, sample):
    study = import_module("suite_order_study")
    from types import SimpleNamespace

    import numpy as np

    s, doc = sample
    d = len(trial.data.TASKS)
    for item in doc["periods"][:-1]:
        for record in item["records"]:
            for i, pin in enumerate(record[1]):
                record[2][i] = [70 if pin == 0 else 20] * d
    chart = SimpleNamespace(expected=np.full((3, d), 20), times=np.full((3, d), 70))
    data = trial.parse(s, doc)
    row = study.examine(s, 2, chart, data)
    report = study.summarize([row], 4)
    assert report["complete"]["both"] == 1 and report["complete"]["neither"] == 3
    assert report["same_proposal"] == 1 and report["shared"]["pairs"] == 0
    assert report["separate"]["methods"]["boundary"]["five_supported"] == 1
    assert sum(sum(report["shared"]["one"][m]) for m in ("current_first", "action_first")) == 32
    data[0]["held"][3] = data[0]["shared"][5]
    with pytest.raises(ValueError, match="split"):
        study.examine(s, 2, chart, data)
