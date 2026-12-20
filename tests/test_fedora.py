"""Frozen package selection and chronology without running any third-party code."""

from __future__ import annotations

import io
import json
import tarfile
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("fedora_trial")


def sample(value=100):
    return {
        "n": 1,
        "unique": 1,
        "exit": 0,
        "order": "a" * 64,
        "outcomes": "b" * 64,
        "inventory": "c" * 64,
        "unordered": "d" * 64,
        "events": "f" * 64,
        "collection": {},
        "deselected": 0,
        "steps": {"call/passed": 1, "setup/passed": 1, "teardown/passed": 1},
        "elapsed": 4 * value,
        "ns": [value, value, 3 * value],
        "rss_kib": 3000,
    }


def test_frame(trial):
    expected = trial.selection.report(trial.selection.BASE)
    assert expected == json.loads((trial.selection.BASE / "selection.json").read_text())
    assert expected["doubled"] == 11 and len(expected["pairs"]) == 16
    pairs = expected["pairs"]
    assert pairs[-1]["high"]["package"] == "python-node-semver"
    assert pairs[-1]["near"]["package"] == "python-dotenv"
    assert len(set(trial.order())) == len(trial.rt.data.load()) == 32
    assert trial.order() == trial.order()
    assert trial.sources() == trial.sources()


def test_eligibility_must_precede_choice(trial):
    t = sample()
    for changes in (
        {"deselected": 1},
        {"steps": {}},
        {"exit": 1},
        {"collection": {"failed": 1}},
        {"steps": {"call/passed": 1, "teardown/failed": 2}},
        {"ns": [0, 100, 100]},
    ):
        assert trial.reasons({"previous": t, "installed": t | changes}) == "unusable"
    assert trial.reasons({"previous": sample(30), "installed": t}) == "eligible"
    assert trial.reasons({"previous": t, "installed": t | {"order": "1" * 64}}) == "changed"
    assert not trial.validate({"failure": "timeout", "elapsed": 812})
    for key, value in (("events", ""), ("elapsed", 3), ("unique", 2), ("rss_kib", 0)):
        with pytest.raises(ValueError):
            trial.validate(t | {key: value})


@pytest.mark.parametrize(("start", "alarm"), [(21, 22), (16, 17), (80, None)])
def test_first_alarm_and_independent_actions(trial, start, alarm):
    observed = []

    def launch(spec):
        observed.append(spec)
        if spec[1] == "monitor" and spec[2] >= start:
            return sample(200)
        return sample()

    r = trial.episode("none", sample(), launch)
    assert r["alarm"] == alarm
    assert len(r["history"]) == (alarm + 1 if alarm else 33)
    assert r["active"] == (alarm == 22)
    assert len(r["panels"]["confirm"]) == (16 if alarm == 22 else 0)
    assert len(r["panels"]["pilot"]) == (3 if alarm == 22 else 0)
    assert len(r["panels"]["assess"]) == 20
    assert len({tuple(spec) for spec in observed}) == len(observed)
    for i, phase in enumerate(("pilot", "confirm", "assess")):
        assert all(
            set(x) == set(trial.rt.ASSESS if i == 2 else trial.rt.ARMS) for x in r["panels"][phase]
        )
    assert not any(x[1] != "assess" and x[-1] == "D" for x in observed)


def test_timeout_and_signature_mismatch(trial):
    def launch(spec):
        if spec[1] == "monitor" and spec[2] == 11:
            return {"failure": "timeout", "elapsed": 9000}
        return sample() | ({"order": "8" * 64} if spec[-1] == "P" else {})

    x = trial.episode("none", sample(), launch)
    assert x["interrupted"] and not x["active"] and len(x["history"]) == 11
    assert len(x["panels"]["assess"]) == 20
    for pair in x["panels"]["assess"]:
        assert not pair["P"][0] and pair["V"][0]


@pytest.mark.parametrize("unsafe", ["../../x", "/abs", "not-root/others", "root/foo"])
def test_only_ordinary_files_under_one_prefix(trial, tmp_path, unsafe):
    tar = tmp_path / "file.tar.gz"
    with tarfile.open(tar, "w:gz") as archive:
        member = tarfile.TarInfo(unsafe)
        if unsafe == "root/foo":
            member.type = tarfile.SYMTYPE
            member.linkname = "elsewhere"
        archive.addfile(member, io.BytesIO(b""))
    with pytest.raises(ValueError):
        trial.rt.data.extract(tar, {"root": "root"}, tmp_path / "dst")


def evaluate(trial, change=None):
    analysis = import_module("fedora_study")
    assert len(analysis.selection()) == 32

    def launch(spec):
        _, stage, i, arm = spec
        phase = sample(200 if arm == "installed" else 70 if arm == "D" else 100)
        if change:
            return change(stage, i, arm, phase)
        return phase

    val = trial.episode("case", sample(), launch)
    guards = {a: a != "D" for a in trial.rt.ASSESS}
    return analysis.judge(val, guards)


def test_unavailable_and_static_control(trial):
    result = evaluate(trial)
    assert result["launches"] == 23 + 4 * 19 + 5 * 20
    assert result["decision"]["mask"] == 1
    assert result["decision"]["cost"] == 44
    assert result["primary_supported"] and result["complete_supported"]
    assert result["assess"]["D"]["package_only"] == list(range(4))
    assert not result["assess"]["D"]["live"]
    assert not result["assess"]["PV"]["live"]
    analysis = import_module("fedora_study")
    eligible = analysis.eligibility(
        {"status": "eligible", "records": {"previous": sample(), "installed": sample()}}
    )
    summary = analysis.totals([eligible | result, {"status": "unusable"}])
    assert summary["selected"] == 2
    assert summary["eligible"] == summary["primary_supported"] == 1
    assert summary["reasons"] == {"supported": 1, "unusable": 1}


@pytest.mark.parametrize(
    ("missing", "reason"),
    [
        ("monitor", "interrupted"),
        ("pilot", "incomplete"),
        ("confirm", "incomplete"),
        ("assess", "incomplete assessment"),
    ],
)
def test_missing_duration_is_never_imputed(trial, missing, reason):
    def timeout(stage, i, arm, original):
        if stage == missing and i == 0:
            return {"failure": "timeout", "elapsed": 1000}
        return original

    result = evaluate(trial, timeout)
    assert result["reason"] == reason and not result["primary_supported"]
    if missing == "monitor":
        assert result["monitor"] == 1
    else:
        row = result["timing"][missing]["P"]
        assert row["errors"] == {"timeout": 1}
        assert row["measured"] == trial.BLOCKS[missing] - 1
        # Incomplete panels never receive votes.
        assert missing not in result


def test_vote_and_correctness_cannot_compensate(trial):
    def swapped(stage, i, arm, original):
        if (stage, i, arm) == ("confirm", 0, "P"):
            return original | {"events": "a" * 64}
        return original

    result = evaluate(trial, swapped)
    assert result["reason"] == "confirmation"
    assert result["held_level"] >= 1
    assert result["confirm"]["P"]["hits"] == [15] * 4
    assert not result["confirm"]["P"]["live"]


def test_held_control_and_diagnostic_do_not_choose(trial):
    def late(stage, i, arm, original):
        return sample(180) if stage == "assess" and arm == "P" else original

    result = evaluate(trial, late)
    assert result["decision"] == evaluate(trial)["decision"]
    assert result["reason"] == "assessment" and result["confirmed"]


def test_no_alarm_but_possible_action(trial):
    def silent(stage, i, arm, original):
        return sample() if stage == "monitor" else original

    result = evaluate(trial, silent)
    assert result["reason"] == "silent" and not result["confirmed"]
    assert result["assess"]["P"]["live"] == list(range(4))
    assert "decision" not in result and result["launches"] == 133
