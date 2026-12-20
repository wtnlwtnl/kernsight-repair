"""Check physical assignment, censoring, content checks and analytical reuse."""

import importlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import pytest


@pytest.fixture
def mod(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    trial = importlib.import_module("language_trial")
    doc = json.loads((trial.data.HERE.parent / "results/language/inputs.json").read_text())
    return trial, doc


def test_roster(mod):
    trial, doc = mod
    all_jobs = list(trial.jobs(doc))
    assert len(all_jobs) == 35
    assert all_jobs == list(trial.jobs(doc))
    assert sum(len(list(trial.schedule(key, row["mode"]))) for key, row in all_jobs) == 15408
    for key, info in all_jobs:
        blocks = defaultdict(list)
        for _, phase, i, arm, order in trial.schedule(key, info["mode"]):
            blocks[phase, i].append((arm, tuple(order)))
        for (phase, _), runs in blocks.items():
            assert len({x[0] for x in runs}) == len(runs)
            assert len({x[1] for x in runs}) == 1
            if phase in ("assess", "preflight"):
                assert {x[0] for x in runs} == set(trial.physical(info["mode"]))


def artificial(trial, doc, key, info, job, slow=False):
    arm = job[3]
    if key == "ctypes":
        count = 1000000
        module = "ctypes"
        args = [-1023, 0, 1, 2, 3, 10, 1025]
        digest = trial.child.fingerprint([args, args])
    else:
        count = info["members"]
        module = doc["patches"]["tar"][arm]
        digest = info["digest"]
    return {
        "status": "ok",
        "elapsed": 0.4,
        "observed": {
            "rss_kib": 2000,
            "module": module,
            "stages": [
                {"digest": digest, "count": count, "ns": (200 if slow else 100)} for _ in range(2)
            ],
        },
    }


def test_censor_one_binding(mod):
    trial, doc = mod
    key = "pandas-2018-package"
    info = doc["inputs"][key]
    calls = Counter()

    def capture(job, reason):
        arm = job[3]
        if reason:
            assert arm == "5" and reason == "timeout"
            return {"status": "skipped", "reason": reason}
        calls[arm] += 1
        if arm == "5":
            return {"status": "timeout", "elapsed": 120.02}
        return artificial(trial, doc, key, info, job)

    groups = trial.observe(doc, key, info, capture)
    assert calls["5"] == 1 and calls["7"] == 85
    assert groups["assess"][0]["7"]["valid"]
    assert not groups["assess"][19]["5"]["valid"]


def test_reject_bad_answers(mod):
    trial, doc = mod
    key = "scipy-2018-whole"
    info = doc["inputs"][key]
    job = next(trial.schedule(key, info["mode"]))
    r = artificial(trial, doc, key, info, job)
    assert trial.valid(doc, info, job[3], r)
    r["observed"]["stages"][0]["digest"] = "bad"
    assert not trial.valid(doc, info, job[3], r)
    r["observed"]["module"] = "other"
    with pytest.raises(ValueError, match="interpreter"):
        trial.valid(doc, info, job[3], r)


@pytest.mark.parametrize("key", ["ctypes", "requests-2026-whole"])
def test_evaluate(mod, key):
    trial, doc = mod
    study = importlib.import_module("language_study")
    info = dict(trial.jobs(doc))[key]

    def capture(job, _):
        slow = job[3] in ("intro", "later") if key == "ctypes" else not int(job[3]) & 2
        return artificial(trial, doc, key, info, job, slow)

    records = trial.observe(doc, key, info, capture)
    out = study.case(key, info, records)
    assert out["issued"] and out["supported"] and out["complete"] and out["constant"]
    assert out["unchanged"]["status"] == "silent"
    assert out["alarm"]["index"] == 24
    assert out["calls"] == {"ok": 210 if key == "ctypes" else 447}
    assert study.tally([out])[info["mode"]]["complete"] == 1
    if key == "ctypes":
        assert out["upstream"]["median_fixed_vs_parent"] == [0.5] * 3
        assert not out["partial"]
    else:
        assert out["partial"] and out["nominee"] == 2
        assert out["assessment"]["7"] == out["assessment"]["base"]


def test_changed_observation_does_not_vote(mod):
    trial, doc = mod
    study = importlib.import_module("language_study")
    key = "pandas-2018-chunks"
    info = doc["inputs"][key]

    def capture(job, _):
        r = artificial(trial, doc, key, info, job, job[3] != "7")
        if job[1] == "assess" and job[3] == "7":
            r["observed"]["stages"][1]["count"] = 55
        return r

    groups = trial.observe(doc, key, info, capture)
    out = study.case(key, info, groups)
    assert out["issued"] and not out["supported"]
    assert out["invalid_outputs"] == 20
    assert out["assessment"]["7"] == {"pairs": 0}


def test_upstream_harness_and_origin(mod):
    _, doc = mod
    tests = importlib.import_module("language_tests")
    assert len(list(tests.commands(doc))) == 13
    prior = "CHECKED_MODULE ctypes\ntest_a (api.A) ... ok\ntest_b (api.B) ... skipped 'why'\nRan 2 tests in 0.23s\nOK (skipped=1)\n"

    def classify(log, code=0):
        return tests.analyze("test_ctypes", "ctypes", {"log": log, "code": code})

    row = classify(prior)
    assert row["status"] == "passed" and row["explicit_passes"] == 1 and row["skipped_lines"] == 1
    assert tests.compare(row, row)["status"] == "preserved"
    assert (
        tests.compare(row, classify(prior.replace("test_a", "test_c")))["status"]
        == "coverage-change"
    )
    assert classify(prior.replace("ctypes", "altered"))["status"] == "incomplete"
    assert classify(prior, None)["status"] == "timeout"
    after = classify(prior + "\nFAIL: test_b (api.B)\n", 1)
    assert tests.compare(row, after) == {
        "status": "new-failure",
        "new_failures": ["test_b (api.B)"],
    }


def test_tar_suite_uses_synthetic_accounts_and_leaves_isolation_intact(mod, tmp_path):
    tests = importlib.import_module("language_tests")
    before = ["bwrap", "--unshare-all", "--cap-drop", "ALL", "--", "/build/python"]
    after = tests.accounts(before, tmp_path)
    assert after[:4] == before[:4]
    assert after[-2:] == before[-2:]
    assert after[4:10] == [
        "--ro-bind",
        tmp_path / "passwd",
        "/etc/passwd",
        "--ro-bind",
        tmp_path / "group",
        "/etc/group",
    ]
    for f in ("passwd", "group"):
        entries = (tmp_path / f).read_text().splitlines()
        assert len(entries) == 2
        assert entries[0].startswith("root:x:0:")
        assert entries[1].startswith("runner:x:")
