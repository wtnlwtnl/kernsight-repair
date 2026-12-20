import copy
import json
from importlib import import_module
from pathlib import Path

import pytest

from kernsight import refresh


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("refresh_study")


@pytest.fixture
def rows(study):
    collection = [p + "::sample" for p in study.trial.rt.PANEL]
    fixtures = {
        "suite": {
            "collected": collection,
            "exit": 0,
            "errors": 0,
            "reports": {name: study.original.PASSES for name in collection},
        },
        "probe": {
            "empty": True,
            "order": study.original.EXPECTED,
            "alive": [0, 0],
            "mutable": [1, 2, 3],
        },
        "mutation": {
            "live": study.EXPECTED,
            "capacity": study.WIDE,
            "retarget_directory": study.OUTSIDE,
        },
    }
    records = {}
    for phase, i, layout, _, role in study.trial.schedule():
        if phase in fixtures:
            ans = copy.deepcopy(fixtures[phase])
        else:
            a, b = {
                "previous": (100, 100),
                "L": (85, 165),
                "K": (202, 95),
                "LK": (85, 95),
                "D": (84, 89),
            }.get(role, (202, 165))
            ans = {"order": "a" * 64, "correct": True, "ns": [a, b, a + b + 15]}
        records.setdefault((phase, layout, i), {})[role] = ans
    return records


def test_refuse_different_source():
    with pytest.raises(ValueError, match="Unrecognized"):
        refresh.propose(b"no edits here", "L")
    with pytest.raises(ValueError, match="Expected"):
        refresh.propose(b"", "D")


def test_unique_blocks_and_budgets(study, rows):
    schedule = list(study.trial.schedule())
    assert len(schedule) == sum(map(len, rows.values())) == 663
    assert schedule == list(study.trial.schedule())
    blocks = {}
    for phase, i, layout, seed, role in schedule:
        block = blocks.setdefault(seed, (phase, layout, i, set()))
        assert block[:3] == (phase, layout, i)
        assert role not in block[3]
        block[3].add(role)
        if phase == "confirm":
            assert role != "D"
    assert len(blocks) == 6 + 3 * 72


def test_positive_and_negative_deadline_evidence(study, rows):
    checks = study.behavior(rows)
    for layout in study.trial.rt.LAYOUTS:
        d = study.timing(rows, layout, checks["outcomes"])
        assert d["alarm"] == 22 and d["primary_supported"]
        assert d["decision"]["mask"] == 3
        assert d["decision"]["cases"] == [[1, 1]]
        assert d["decision"]["cost"] == 76
        assert d["assess"]["L"]["hits"] == [20, 20, 0, 0]
        # K meets the total cap but cannot save a strict 20% (297 vs 367).
        assert d["assess"]["K"]["hits"] == [0, 0, 0, 0]
        assert d["decision"]["level"] == d["held_level"] > 0
        assert json.loads(json.dumps(d)) == d


def test_changed_leaf_veto_and_unsupported_ancestor(study, rows):
    rows["mutation", "", 1]["LK"]["retarget_directory"] = [[1, 10], [1, 10]]
    rows["mutation", "", 0]["L"]["live"]["remove_leaf"] = [1, 3]
    r = study.behavior(rows)["outcomes"]
    assert not r["L"]["guard"] and r["LK"]["guard"]
    decision = study.timing(rows, "nested", r)
    assert decision["decision"]["level"] == 0
    assert decision["primary_supported"]


@pytest.mark.parametrize("change", ["eviction", "late", "reference", "early", "panel"])
def test_abstention_or_veto(study, rows, change):
    if change == "eviction":
        rows["mutation", "", 1]["LK"]["capacity"].pop()
    elif change == "late":
        rows["probe", "", 0]["LK"]["mutable"].pop()
    elif change == "reference":
        rows["probe", "", 0]["LK"]["alive"] = [8, 128]
    elif change == "early":
        for i in [16, 17]:
            rows["monitor", "nested", i]["previous"]["ns"] = [900, 900, 1801]
    else:
        rows["suite", "", 1]["LK"]["reports"].popitem()
    r = study.behavior(rows)["outcomes"]
    d = study.timing(rows, "nested", r)
    assert not d["primary_supported"]
    assert d["ignoring_checks"]["level"] > 0
    if change == "early":
        assert not d["timely"] and d["decision"] is None
    else:
        assert not r["LK"]["guard"] and d["marked"]["level"] == -1


def test_missing_controls_and_failed_invocations(study, rows):
    rows["mutation", "", 1]["installed"] = {"failure": "timeout"}
    with pytest.raises(ValueError, match="unmodified"):
        study.behavior(rows)
    rows["assess", "nested", 1]["D"] = {"failure": "timeout"}
    with pytest.raises(ValueError, match="Incomplete"):
        study.panel(rows, "nested")


def test_k_suffices_for_the_other_stage_alone(study, rows):
    for (phase, _, _), group in rows.items():
        if phase in ("pilot", "confirm", "assess"):
            group["K"]["ns"] = [179, 95, 298]
    guards = study.behavior(rows)["outcomes"]
    result = study.timing(rows, "nested", guards)
    assert result["assess"]["K"]["hits"] == [20, 0, 20, 0]
    assert result["decision"]["cases"] == [[1, 1], [2, 2]]
    assert result["held_level"] >= 1
