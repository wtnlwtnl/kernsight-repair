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
