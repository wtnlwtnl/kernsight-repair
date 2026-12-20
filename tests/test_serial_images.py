"""Deterministic timing and pixel-level checks for the randomized image experiment."""

import json
from importlib import import_module
from pathlib import Path

import pytest

from kernsight import jobs, pilot


@pytest.fixture
def impl(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("serial_images"), import_module("serial_images_study")


class Code:
    def __init__(self, *, break_large=False, constant=False):
        self.break_large = break_large
        self.constant = constant

    def block(self, ops, linked, ticket, order, binding, timed):
        measurements = []
        valid = []
        for mask in order:
            if not timed:
                t = [0] * 3
            elif binding == 3 or self.constant:
                t = [100] * 3
            else:
                t = [100 if mask & 1 else 900, 100 if mask & 2 else 220, 100]
            measurements.append(t)
            valid.append([int(self.break_large and ticket > 800 and mask != 0), 0, 0])
        return [ticket, list(order), measurements, valid]


def fixture(impl, code):
    trial, study = impl
    s = next(t for t in trial.specifications() if t["installed"] == 4)
    doc = trial.record(s, code)
    replay = trial.replay(s, json.loads(json.dumps(doc)))
    return doc, replay, study.summary(replay, doc)


def test_physical_calls_and_verdict(impl):
    doc, data, case = fixture(impl, Code())
    _t, study = impl
    assert len(doc["bits"]) == 24 + 13
    assert case["actions"] == [3]
    assert (case["calls"]["confirm"], case["calls"]["bsds"], case["calls"]["large"]) == (
        52,
        1600,
        800,
    )
    assert data.signals["serial"] == data.spec["m"] + 8
    assert data.signals["two"] == data.spec["m"] + 2
    primary = case["procedures"]["serial"]
    assert primary["cost"] == 73 and primary["issued"] and primary["opposite"]
    assert primary["assessment"]["bsds"]["both"]
    assert not primary["assessment"]["large"]["both"]
    assert primary["assessment"]["absolute"]["both"]
    assert case["procedures"]["top2"]["cost"] == 64
    assert not case["procedures"]["fixed"]["issued"]
    report = study.group([case])["procedures"]["serial"]
    assert report["membership"] == {"first": 1, "exact_set": 1, "all_in_top_two": 1}
    assert report["tests"]["absolute"]["strong"] == 1


def test_veto_in_assessment(impl):
    _doc, _replayed, case = fixture(impl, Code(break_large=True))
    primary = case["procedures"]["serial"]
    assert primary["issued"] and primary["opposite"]
    assert primary["assessment"]["bsds"]["both"]
    assert not primary["assessment"]["absolute"]["both"]
    assert not primary["assessment"]["large"]["relative"]
    assert all(not side["valid"] for side in primary["assessment"]["large"]["sides"])


def test_silent(impl):
    doc, _replayed, case = fixture(impl, Code(constant=True))
    assert len(doc["bits"]) == 24 and not case["actions"]
    assert all(
        not c["order"] and not c["issued"] and not c["cost"] for c in case["procedures"].values()
    )


def test_observed_order_audit(impl):
    doc, replayed, _ = fixture(impl, Code())
    t, _ = impl
    doc["bits"][-1] ^= 1
    with pytest.raises(ValueError):
        t.replay(replayed.spec, doc)
    doc["bits"][-1] ^= 1
    doc["entries"][-1][1][1].reverse()
    with pytest.raises(ValueError):
        t.replay(replayed.spec, doc)


def test_area_and_exact_equality(impl, monkeypatch):
    trial, study = impl
    monkeypatch.setattr(study, "areas", lambda: {801: trial.AREA * 2})
    block = pilot.Block(
        801,
        (0, 1, 2, 3),
        {0: (400, 100, 100), 1: (300, 100, 79), 2: (300, 100, 80), 3: (301, 100, 78)},
        dict.fromkeys(range(4), True),
    )
    votes = study.votes([block], (200,) * 3, (1, 2, 3), scale=True)
    assert votes[1] == (1, 1, (1,) * 8)
    assert votes[2] == (1, 0, (0,) * 8)
    assert votes[3] == (1, 1, (1, 0) * 4)
    plain = study.votes([block], (200,) * 3, (1, 2, 3))
    assert plain[1] == (1, 1, (0,) * 8)


def test_late_history_cannot_change_rank(impl):
    t, _study = impl
    spec = next(s for s in t.specifications() if s["group"] == "mixed")
    ref = jobs.Observation((100, 100, 100), (1, 1, 1))
    a = jobs.Observation((300, 210, 100), (1, 1, 1))
    b = jobs.Observation((10, 700, 100), (1, 1, 1))
    k = spec["m"]
    first = [(ref, ref)] * k + [(a, ref)] * 8
    left, right = [t.triggers(spec, [ref] * 16, first + [(row, ref)] * (16 - k)) for row in (a, b)]
    assert left.signals == right.signals and left.rankings == right.rankings
    assert left.rankings["paired"] == (0, 1, 2)
