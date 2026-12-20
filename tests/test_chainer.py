"""Small artificial observations for the upstream schedule and its independent verifier."""

from __future__ import annotations

from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("chainer_study")


def launch(x, y, *, names="a"):
    return {
        "exit": 0,
        "n": 51,
        "distinct": 51,
        "order": "d" * 64,
        "outcomes": "b" * 64,
        "names": names * 64,
        "aligned": True,
        "steps": {"setup/passed": 50, "setup/skipped": 1, "teardown/passed": 51},
        "errors": {},
        "messages": [],
        "valid": True,
        "ns": [x, y, x + y + 50],
        "elapsed": x + y + 100,
        "peak_kib": 1024,
    }


def fake(study, scenario=None):
    def call(spec):
        phase, i, _, arm = spec
        if arm == "previous":
            x, y = (330, 330) if scenario == "early" and i >= 16 else (100, 100)
            result = launch(x, y, names="c")
        elif scenario == "silent" and phase == "monitor":
            result = launch(100, 100)
        elif scenario == "none":
            result = launch(280, 280)
        elif scenario == "single" and arm == 1:
            result = launch(90, 90)
        else:
            x, y = [(330, 330), (70, 190), (190, 70), (70, 70)][arm]
            result = launch(x, y)
        rows.append({"spec": spec, "result": result})
        return result

    rows = []
    study.trial.run(call)
    return rows


def analysis(study, rows, **kwargs):
    checks = dict.fromkeys(study.trial.ARMS, True)
    checks.update({int(k): False for k in kwargs.get("veto", [])})
    return study.summarize(rows, study.trial.replay(rows), checks)


def test_upstream_joint_case(study):
    rows = fake(study)
    s = analysis(study, rows)
    assert s["timely"] and s["alarm"] == 24 and s["n"] == 51
    assert s["launches"] == 25 + 12 + 64 + 80
    assert s["pipeline_success"]
    assert s["methods"]["boundary"]["map"] == [1, 1, 2, 3]
    assert not s["methods"]["fixed"]["held"]
    assert s["assessment"]["E"]["hits"] == [20, 0, 20, 0]
    assert not analysis(study, rows, veto=[2])["pipeline_success"]


def test_single_only_pays_for_two_versions(study):
    rows = fake(study, "single")
    s = analysis(study, rows)
    assert s["decision"]["mask"] == 1 and s["phases"]["confirmation"] == 32
    assert s["methods"]["boundary"]["map"] == [1, 1, 1, 1]
    assert s["pipeline_success"] and s["exact_support"]


@pytest.mark.parametrize("kind", ["early", "silent"])
def test_wrong_trigger_is_no_success(study, kind):
    s = analysis(study, fake(study, kind))
    assert s["decision"] is None and not s["pipeline_success"]
    assert s["methods"]["boundary"]["supported"]
    assert s["phases"]["monitor"] == (18 if kind == "early" else 35)


def test_no_confirmation_after_abstention(study):
    s = analysis(study, fake(study, "none"))
    assert "confirmation" not in s and s["decision"]["cost"] == 12
    assert not s["pipeline_success"] and s["phases"]["assessment"] == 80


def test_behavioral_disagreement_invalidates_assessment_only(study):
    rows = fake(study)
    base = analysis(study, rows)
    record = next(x for x in rows if x["spec"][0] == "assessment" and x["spec"][-1] == 3)
    record["result"]["names"] = "9" * 64
    changed = analysis(study, rows)
    assert base["decision"] == changed["decision"]
    assert changed["assessment"]["DE"]["valid"] == 19
    assert not changed["pipeline_success"]


@pytest.mark.parametrize("bad", ["duration", "steps", "extra", "missing", "seed", "outcome"])
def test_malformed_or_changed_run_is_not_admitted(study, bad):
    rows = fake(study)
    if bad == "duration":
        rows[0]["result"]["ns"][2] = 11
    elif bad == "steps":
        rows[0]["result"]["steps"]["call/passed"] = 1
    elif bad == "extra":
        rows.append(rows[-1])
    elif bad == "missing":
        rows.pop(1)
    elif bad == "seed":
        rows[-1]["spec"][2] += 1
    else:
        rows[1]["result"]["outcomes"] = "e" * 64
    with pytest.raises(ValueError):
        study.trial.replay(rows)
