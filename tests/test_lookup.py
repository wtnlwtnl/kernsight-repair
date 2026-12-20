import copy
import json
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("lookup_study")


@pytest.fixture
def rows(study):
    panel = [s + "::trial" for s in study.rt.PANEL]
    suite = {
        "collected": panel,
        "reports": {name: copy.deepcopy(study.PASSES) for name in panel},
        "errors": 0,
        "exit": 0,
    }
    probe = {"empty": True, "order": study.EXPECTED, "alive": [0, 0], "mutable": [1, 2]}
    trial = {}
    for phase, i, layout, _, role in study.trial.schedule():
        if phase == "suite":
            obs = suite
        elif phase == "probe":
            obs = probe
        else:
            x, y = {
                "D": (90, 160),
                "F": (250, 90),
                "DF": (90, 90),
                "previous": (100, 100),
            }.get(role, (250, 160))
            obs = {"order": "a", "correct": True, "ns": [x, y, x + y + 25]}
        trial.setdefault((phase, layout, i), {})[role] = copy.deepcopy(obs)
    return trial


def test_layout_experiment(study, rows):
    assert sum(map(len, rows.values())) == 839
    summary = study.behavior(rows)
    for name in study.rt.LAYOUTS:
        result = study.timing(rows, name, summary)
        assert result["alarm"] == study.trial.CHANGE + 1
        assert result["decision"]["cases"] == [[1, 1]]
        assert result["decision"]["mask"] == 3
        assert result["decision"]["level"] == result["held_level"] > 1
        assert result["assessment"]["D"]["hits"] == [20, 20, 0, 0]
        assert json.loads(json.dumps(result)) == result


def test_lifetime_veto_limits_only_reports_that_use_that_arm(study, rows):
    rows["probe", "", 0]["D"]["alive"] = [8, 128]
    gates = study.behavior(rows)
    assert not gates["arms"]["D"]["guard"]
    x = study.timing(rows, "empty", gates)
    assert x["without_guards"]["level"] > 0
    assert x["decision"]["level"] == 0


def test_missing_teardown_is_lost_pass(study, rows):
    first = study.rt.PANEL[0] + "::trial"
    rows["suite", "", 1]["F"]["reports"][first].pop()
    audit = study.behavior(rows)
    assert audit["arms"]["F"]["lost"] == [[], [first]]
    assert not audit["arms"]["F"]["guard"]
    rows["suite", "", 1]["installed"]["exit"] = 2
    with pytest.raises(ValueError, match="Inconclusive"):
        study.behavior(rows)


def test_fresh_assessment_is_kept_out_of_selection(study, rows):
    summary = study.behavior(rows)
    orig = study.timing(rows, "nested", summary)
    for i in range(20):
        rows["assess", "nested", i]["DF"]["correct"] = False
    changed = study.timing(rows, "nested", summary)
    assert orig["decision"] == changed["decision"]
    assert changed["held_level"] == -1


def test_reject_invalid_layout_or_duration(study, rows):
    rows["monitor", "empty", 1]["previous"]["order"] = "b"
    with pytest.raises(ValueError, match="Monitoring"):
        study.observations(rows, "empty")
    rows["pilot", "spread", 1]["D"]["ns"] = [10, 20, 29]
    with pytest.raises(ValueError, match="phase times"):
        study.observations(rows, "spread")


def test_paired_seed_and_fixed_ordering(study):
    schedule = list(study.trial.schedule())
    grouped = {}
    for phase, i, layout, seed, name in schedule:
        if seed in grouped:
            assert grouped[seed][:3] == (phase, i, layout)
        else:
            grouped[seed] = (phase, i, layout, set())
        assert name not in grouped[seed][3]
        grouped[seed][3].add(name)
    assert len(grouped) == 4 + 3 * (33 + 3 + 16 + 20)
    assert schedule == list(study.trial.schedule())


def test_reject_unknown_patch(study):
    with pytest.raises(ValueError, match="unique"):
        study.rt.edit("unrelated = 1", "D")
    with pytest.raises(ValueError, match="Unexpected"):
        study.rt.edit("", "x")


def test_max_radius_strict_gain_and_inclusive_deadline(study, rows):
    for i, times in enumerate(((130, 110, 250), (131, 99, 240), (130, 116, 250))):
        # The control's sum is 410, so 246 would only tie the 40% saving.
        rows["pilot", "empty", i]["D"]["ns"] = list(times)
    group = study.observations(rows, "empty")[1]
    assert study.tight_hits(group, 1, (100, 100)) == 1
    assert study.tight_hits(group, 1, (101, 100)) == 2
    rows["pilot", "empty", 0]["D"]["correct"] = False
    group = study.observations(rows, "empty")[1]
    assert study.tight_hits(group, 1, (100, 100)) == 0
