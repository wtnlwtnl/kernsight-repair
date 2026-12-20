import gzip
import json
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def implementation(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("serial_packages"), import_module("serial_packages_study")


def simulation(trial, *, quiet=False, single=False, gap=False, failure=None):
    path = Path(__file__).resolve().parents[1] / "results" / "fedora" / "sessions.jsonl.gz"
    with gzip.open(path, "rt") as f:
        ref = json.loads(f.readline())["result"]

    class Program:
        def launch(self, name, arm):
            values = {
                "previous": [100, 100],
                "installed": [900, 180],
                "P": [100, 100 if single else 180],
                "V": [900, 100],
                "PV": [100, 100],
            }
            key = arm if active else "previous"
            ns = values[key]
            return dict(ref, ns=[*ns, sum(ns)], outcomes="a" * 64 if fail else ref["outcomes"])

    runner = Program()
    active, fail = True, False

    def record(key, rnd):
        nonlocal active, fail
        active = key[1] != "monitor" or not quiet and (not gap or key[2] != 9)
        fail = key[1] == failure
        return trial.measured(key, rnd, runner)

    return trial.episode("example", 4, trial.rt.signature(ref), record)


@pytest.mark.parametrize("single", [False, True])
def test_accounting(implementation, single):
    trial, study = implementation
    case = simulation(trial, single=single)
    info = study.analyze(case)
    assert case.launches == 64 + 64 + (80 if single else 160)
    assert info["choices"] == ([1] * 4 if single else [1, 1, 3, 3])
    assert all(info["held"])
    d = info["plans"]
    assert d["serial"]["delay"] == 8 and d["ordinary_two"]["delay"] == 2
    assert d["serial"]["supported_strong"] and d["serial"]["decision"] == 64
    assert d["run"]["supported"] and d["ordinary_two"]["issued"]
    assert not d["priced_two"]["issued"]
    assert d["serial"]["monitor_calls"] == 40
    summary = study.summarize([info] + [{}] * 15)
    assert summary["both"] == summary["eligible"] == 1
    assert summary["alarms"]["serial"]["pairs"] == int(not single)


def test_dip_one_gap(implementation):
    trial, study = implementation
    info = study.analyze(simulation(trial, gap=True))
    assert info["plans"]["serial"]["delay"] == 11
    assert info["plans"]["run"]["delay"] == 14


def test_silence_does_not_erase_assessment(implementation):
    trial, study = implementation
    result = study.analyze(simulation(trial, quiet=True))
    assert result["held"] == [True, True]
    assert not any(v["issued"] for v in result["plans"].values())
    assert all(v["decision"] == 0 for v in result["plans"].values())


@pytest.mark.parametrize("phase", ["monitor", "warm", "pilot"])
def test_failed_invocations(implementation, phase):
    trial, study = implementation
    info = study.analyze(simulation(trial, failure=phase))
    assert info["errors"] and info["choices"] is None
    assert not any(r["issued"] for r in info["plans"].values())


def test_invalid_confirmation_cannot_issue(implementation):
    trial, study = implementation
    info = study.analyze(simulation(trial, failure="confirm"))
    assert info["errors"] and info["choices"]
    assert not any(r["issued"] for r in info["plans"].values())
    assert info["held"] == [True, True]
    assert info["plans"]["serial"]["decision"] == 64


def test_later_failure_cannot_modify_issuance(implementation):
    trial, study = implementation
    good = study.analyze(simulation(trial))
    bad = study.analyze(simulation(trial, failure="assess"))
    assert bad["errors"] and bad["held"] == [False, False]
    assert good["plans"]["serial"]["supported_strong"]
    for name in study.METHODS:
        first = good["plans"][name]
        assert {**first, "supported": False, "supported_strong": False} == bad["plans"][name]
