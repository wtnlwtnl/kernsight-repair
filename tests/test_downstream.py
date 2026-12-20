import importlib
from collections import Counter
from pathlib import Path

import pytest

from kernsight import component_rules as rules


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("downstream_study")


def test_balanced_schedule_and_reference_first(study):
    t = study.trial
    order = list(t.schedule())
    assert order == list(t.schedule()) and len(order) == 2624
    assert len({tuple(spec) for spec in order}) == len(order)
    for phase in t.PHASES:
        for name in t.PACKAGES:
            sample = [(z[2], z[4]) for z in order if z[3] == name and z[0] == phase]
            assert sample[:16] == [(i, "previous") for i in range(16)]
            assert Counter(k for i, k in sample[16:]) == dict.fromkeys(t.rt.ARMS, 160)
            assert [i for i, k in sample[16:]] == sorted(i for i, k in sample[16:])
    assert study.threshold(160) == 93


def test_selection_requires_both_previous_rejections(study):
    t = study.trial
    items = {k: {"decision": {"mask": 3}, "confirmed": False} for k in t.PACKAGES}
    items["third"] = {"decision": {"mask": 1}, "confirmed": True}
    assert t.selected({"projects": items}) == list(t.PACKAGES)
    items["third"]["decision"]["mask"] = 3
    with pytest.raises(ValueError, match="nominees"):
        t.selected({"projects": items})


def row(i, first=(110, 170), second=(170, 170)):
    return rules.Row(i, {0: (200, 200), 1: first, 2: second, 3: (100, 100)})


def test_frozen_two_way_switch_separate_from_both_fixed_rules(study):
    data = [row(i) for i in range(160)]
    result = study.contrast(data, (150, 150), dict.fromkeys(range(4), True), 93)
    assert result["lost"] == 160 and result["gained"] == 0
    assert result["policies"]["switch"]["assignment"] == [1, 1, 3, 3]
    assert result["policies"]["switch"]["complete"]
    assert not result["policies"]["P"]["complete"]
    assert not result["policies"]["PV"]["complete"]
    assert study.serial(data) is None
    assert [z["offset"] for z in study.trend(data, (150, 150))] == [0, 40, 80, 120]


def test_invalid_alternative_supplies_no_miss_and_recommendation_vetoes(study):
    data = [row(i) for i in range(160)]
    data[2] = row(2, second=None)
    guards = dict.fromkeys(range(4), True)
    result = study.contrast(data, (150, 150), guards, 93)
    assert result["misses"]["V"] == [159] * 4
    assert result["policies"]["switch"]["complete"]
    data[4] = row(4, first=None)
    result = study.contrast(data, (150, 150), guards, 93)
    assert not result["policies"]["switch"]["complete"]
    data[4] = row(4)
    guards[3] = False
    assert not study.contrast(data, (150, 150), guards, 93)["policies"]["switch"]["complete"]


def test_validate_complete_block_no_time_substitution(study):
    blocks = {i: {a: (True, True, (100, 80)) for a in study.ARMS} for i in range(160)}
    assert len(study.prepare(blocks)) == 160
    blocks[2]["V"] = (True, False, (98, 81))
    assert study.prepare(blocks)[2].variants[2] is None
    blocks[2]["V"] = (False, False, None)
    assert study.prepare(blocks) is None
    blocks[2].pop("V")
    with pytest.raises(ValueError, match="Missing"):
        study.prepare(blocks)


def test_per_panel_drifts_do_not_redefine_old_limits(study):
    assert study.changed_limits([(96, 110), (102, 110)] * 8) == (148.5, 165.0)
    assert study.changed_limits([(100, 100)] * 15 + [None]) is None
    assert study.original({"limits_ms": [474.830259, 264.61637025]}) == (474830259, 264616370.25)


def test_row_order_verification_precedes_score(study):
    t = study.trial
    r = {
        "spec": next(t.schedule()),
        "index": 0,
        "start": 451,
        "result": {"failure": "timeout", "elapsed": 4},
    }
    assert not t.check(r, 0, r["spec"], {})
    with pytest.raises(ValueError, match="order"):
        t.check(r, 1, r["spec"], {})
