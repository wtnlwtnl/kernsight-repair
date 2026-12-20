"""A physical rerun may share a confirmation only for identical nominated actions."""

import json
from collections import Counter
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("neutral_images")


class Engine:
    def __init__(self, constant=False):
        self.constant = constant

    def block(self, ops, linked, ticket, order, binding, timed):
        rows = []
        for mask in order:
            if not timed:
                y = [0] * 3
            elif ticket >= 1000:
                y = [5] * 3
            elif binding == 3 or self.constant:
                y = [100] * 3
            else:
                y = [100 if mask & 1 else 900, 100 if mask & 2 else 220, 100]
            rows.append(y)
        return [ticket, list(order), rows, [[0] * 3 for _ in order]]


def episode(trial, load, *, constant=False):
    spec = next(x for x in trial.schedule() if x["load"] == load and x["installed"] == 4)
    spec.update(m=4, small=[] if load == "full" else list(range(3, 25, 3)))
    doc = trial.record(spec, Engine(constant=constant))
    item = trial.replay(spec, json.loads(json.dumps(doc)))
    return item, doc


def test_schedule(trial):
    a = trial.schedule()
    assert a == trial.schedule()
    assert len({(t["index"], t["load"]) for t in a}) == 360
    for mode in trial.PANEL:
        part = [s for s in a if s["load"] == mode]
        assert Counter(t["group"] for t in part) == {
            "mixed": 120,
            "sham": 20,
            "forward": 20,
            "reversed": 20,
        }
        assert all(len(t["small"]) == (0 if mode == "full" else 8) for t in part)
    assert len({(t["index"], t["m"]) for t in a}) == 180


def test_region(trial):
    x = bytes(range(65)) * 64 * 4
    engine = SimpleNamespace(inputs={i: (65, 64, x) for i in range(200)})
    trial.add_regions(engine)
    assert engine.inputs[1199] == (64, 64, x[:256] * 64)
    with pytest.raises(ValueError):
        trial.add_regions(engine)


def test_full_and_mixed(trial):
    full, d = episode(trial, "full")
    assert set(full.signals.values()) == {12}
    assert len(full.plans) == 4 and set(full.actions) == {3}
    assert len(d["bits"]) == 37
    mixed, d = episode(trial, "mixed_sizes")
    assert mixed.signals == {"binary": None, "run": None, "known": 16, "revised": 16}
    assert set(mixed.plans) == {"known", "revised"} and set(mixed.actions) == {3}
    assert len(d["bits"]) == 37
    d["bits"][-1] ^= 1
    with pytest.raises(ValueError):
        trial.replay(mixed.spec, d)


def test_silence(trial):
    item, d = episode(trial, "mixed_sizes", constant=True)
    assert not item.plans and not item.actions and not item.rankings
    assert not any(item.signals.values()) and len(d["bits"]) == 24
    d["entries"][25][1][0] += 1
    with pytest.raises(ValueError):
        trial.replay(item.spec, d)


def test_summary(trial):
    study = import_module("neutral_images_study")
    item, d = episode(trial, "mixed_sizes")
    row = study.summary(item, d)
    group = study.group([row])
    assert group["calls"]["confirm"] == 52
    assert group["procedures"]["revised"]["tests"]["bsds"]["both"] == 1
    assert group["procedures"]["run"]["timely"] == 0
    assert group["revised_minus"]["binary"]["bsds"] == {"gain": 1, "loss": 0}
    assert group["paired"]["alarms"] == {"new_timely": 1}
    assert group["paired"]["deferred"] == {}
    spec = dict(item.spec, small=[2, 3, 9, 12, 15, 18, 21, 24])
    newer = trial.record(spec, Engine())
    deferred = study.summary(trial.replay(spec, newer), newer)
    assert deferred["immediate"] == 14
    assert deferred["procedures"]["revised"]["signal"] == 16
    assert study.contrast([deferred])["deferred"] == {"timely": 1}
    item.signals["binary"] = 14
    with pytest.raises(ValueError):
        study.summary(item, d)
    item, d = episode(trial, "full", constant=True)
    row = study.summary(item, d)
    assert not row["actions"] and row["immediate"] is None
    assert study.group([row])["immediate"] == {"silent": 1}
