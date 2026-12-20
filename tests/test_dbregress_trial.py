"""Exercise complete source-rollback decisions and censoring on synthetic executions."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def mod(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("dbregress_study")


def fake(m, edit=None):
    meta = {"name": "study", "units": [1, 2, 3], "timeout": 1, "expected": {"rows": 1}}
    times = {
        "base": (100, 100),
        "candidate": (200, 200),
        "fixed": (90, 90),
        "1": (40, 190),
        "2": (190, 40),
        "3": (52, 52),
        "4": (180, 200),
        "5": (160, 160),
        "6": (170, 170),
        "7": (47, 47),
    }
    build = {"groups": [[0], [1], [2]], "versions": times}

    def call(job, skip):
        if skip:
            return {"status": "skipped", "reason": skip}
        _, phase, i, arm, stage = job
        t = times[arm][0 if stage == "primary" else 1]
        sample = {"time": t, "rows": 1, "wall": 10000, "status": "ok", "digest": stage}
        if edit:
            edit(phase, i, arm, stage, sample)
        return sample

    return meta, build, m.trial.observe(meta, build, call)


def test_decision_negative_control_and_scope(mod):
    spec, build, table = fake(mod)
    stats = mod.one(spec, build, table)
    assert stats["status"] == "timely" and stats["alarm"]["index"] == 24
    assert stats["unchanged"]["index"] is None
    assert stats["alarm"]["trigger"] == ["job", "primary", "control"]
    assert stats["units"] == [0, 1] and stats["policy"] == [1, 1, 2, 3]
    assert stats["partial"] and stats["varying"] and not stats["constant"]
    assert stats["assessment"]["base"]["hits"] == [20] * 4
    assert stats["confirmation"]["n"] == 13 and stats["confirmation"]["cut"] == 10
    assert stats["calls"]["ok"] == len(list(mod.trial.specs(spec, build)))


def test_order(mod):
    spec, build, _ = fake(mod)
    schedule = list(mod.trial.specs(spec, build))
    assert schedule == list(mod.trial.specs(spec, build))
    assert len({tuple(x) for x in schedule}) == len(schedule)
    early = [row for row in schedule if row[1] == "confirm" and row[2] == 0]
    assert [r[-1] for r in early] == [r[-1] for r in early[:2]] * 8
    assert {r[3] for r in early} == {"candidate", *map(str, range(1, 8))}


def test_trial_ignores_assessment_and_suffix_before_issuing(mod):
    def spoil(phase, i, arm, stage, r):
        if arm == "3" and (phase == "assess" or phase == "confirm" and i >= 13):
            r["digest"] = "other"

    bad = mod.one(*fake(mod, spoil))
    good = mod.one(*fake(mod))
    for key in ("status", "issued", "nominee", "policy", "cost", "confirmation"):
        assert bad[key] == good[key]
    assert bad["issued"] and not bad["supported"]
    assert bad["assessment"]["3"] == {"pairs": 0}


def test_cannot_use_wrong_answer_for_necessity(mod):
    def veto(phase, i, arm, stage, r):
        if phase == "preflight" and arm == "1":
            r["digest"] = "mismatch"

    stats = mod.one(*fake(mod, veto))
    assert not stats["eligible"]["1"]
    assert stats["pilot"]["3"][1:] == [3, 0]
    assert not stats["issued"]


def test_failure_during_control(mod):
    def fail(phase, i, arm, stage, r):
        if phase == "preflight" and arm == "candidate" and stage == "control":
            r["status"] = "timeout"
            r["wall"] = 10**9

    stats = mod.one(*fake(mod, fail))
    assert not stats["issued"] and stats["status"] == "ineligible"
    assert stats["calls"]["timeout"] == 1 and stats["calls"]["skipped"] > 100
    with pytest.raises(ValueError, match="Truncated"):
        mod.trial.valid({"timeout": 1}, "control", {"status": "timeout", "wall": 999})


def test_first_alarm_uses_no_future_release(mod):
    def early(phase, i, arm, stage, r):
        if phase == "reference" and i in (18, 19) and stage == "primary":
            r["time"] = 210

    result = mod.one(*fake(mod, early))
    assert result["alarm"]["index"] == result["unchanged"]["index"] == 19
    assert not result["issued"] and "nominee" not in result
