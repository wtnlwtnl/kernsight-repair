import json
from collections import Counter
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("physical_trial")


@pytest.fixture
def spec(trial):
    return next(s for s in trial.specifications() if s["installed"] == 1)


class Program:
    def __init__(self, *, wrong_test=False, wrong_guard=0, unchanged=False, no_choice=False):
        self.wrong_test = wrong_test
        self.wrong_guard = wrong_guard
        self.unchanged = unchanged
        self.no_choice = no_choice

    def block(self, ops, linked, token, order, initial, timed):
        times, diffs = [], []
        for action in order:
            if not timed:
                t = [0, 0, 0]
            elif initial == 6 or self.unchanged:
                t = [100, 100, 100]
            else:
                t = [60 if action & 1 else 230, 80 if action & 2 else 230, 50]
            times.append(t)
            invalid = action and (
                (token >= 300 and self.wrong_test)
                or (token < 0 and self.wrong_guard == action)
                or self.no_choice
            )
            diffs.append([int(invalid), 0, 0])
        return [token, order, times, diffs]


def test_paired_periods_and_real_omissions(trial, spec):
    r = trial.collect(spec, Program())
    assert trial.replay(spec, json.loads(json.dumps(r))) == r
    assert r["decision"]["mask"] == 3
    reports = r["decision"]["reports"]
    assert set(reports) == set(trial.PERIODS)
    assert reports["rule"]["level"] > 0
    assert reports["fixed"]["level"] == reports["switch"]["level"] == 0
    assert reports["repeat"] == reports["rule"]
    assert reports["fixed"]["calls"] == 67
    assert reports["rule"]["calls"] == reports["required"]["calls"] == 73
    assert reports["eight"]["calls"] == 125
    assert reports["eight"]["pruned"] == 73
    assert r["held"]["rule"] > 0 and r["held"]["fixed"] == 0
    assert Counter(phase for phase, _ in r["log"])["held"] == 200
    for name, report in reports.items():
        assert (
            sum(len(obs[1]) for phase, obs in r["log"] if phase in ("pilot", name))
            == report["calls"]
        )


def test_no_measurement_beyond_rejection(trial, spec):
    clean = trial.collect(spec, Program(unchanged=True))
    assert not clean["decision"]["timely"]
    assert {p for p, _ in clean["log"]} == {"warm", "prior", "current"}
    for row in (clean, trial.collect(spec, Program(no_choice=True))):
        assert "reports" not in row["decision"]
        assert not row["held"]
        assert set(trial.PERIODS).isdisjoint(p for p, _ in row["log"])
        assert trial.replay(spec, row) is row


def test_assessment_and_veto(trial, spec):
    ok = trial.collect(spec, Program())
    bad = trial.collect(spec, Program(wrong_test=True))
    assert set(bad["held"].values()) == {-1}
    assert bad["decision"] == ok["decision"]
    guard = trial.collect(spec, Program(wrong_guard=2))["decision"]["reports"]
    assert guard["rule"]["level"] == 0 < guard["rule"]["before_guards"]
    bad_all = trial.collect(spec, Program(wrong_guard=3))["decision"]["reports"]
    assert all(report["level"] == -1 for report in bad_all.values())


@pytest.mark.parametrize("mode", ["phase", "order", "bad time", "extra", "summary", "assignment"])
def test_inconsistent_replay(trial, spec, mode):
    r = json.loads(json.dumps(trial.collect(spec, Program())))
    if mode == "phase":
        r["log"][0][0] = "current"
    if mode == "order":
        r["log"][-1][1][1].reverse()
    if mode == "bad time":
        r["log"][-1][1][2][0][0] = 0
    if mode == "extra":
        r["log"].append(r["log"][-1])
    if mode == "summary":
        r["decision"]["reports"]["rule"]["calls"] = 20
    if mode == "assignment":
        r["case"]["periods"].reverse()
    with pytest.raises(ValueError):
        trial.replay(spec, r)


def test_real_schedule(trial):
    rows = list(trial.specifications())
    assert rows == list(trial.specifications())
    assert len({s["index"] for s in rows}) == len(rows) == 180
    assert Counter(s["group"] for s in rows) == {
        "mixed": 120,
        "forward": 20,
        "reversed": 20,
        "sham": 20,
    }
    assert all(len(s["periods"]) == 6 and set(s["periods"]) == set(trial.PERIODS) for s in rows)
    assert all(20 <= s["change"] <= 28 for s in rows)
    assert all(
        trial.priorities(s["index"], "confirmation", 2)
        == trial.priorities(s["index"], "confirmation", 13)[:2]
        for s in rows
    )


def test_audit_every_physical_policy(trial, spec):
    analysis = import_module("physical_study")
    win = analysis.audit(trial.collect(spec, Program()))
    lost = analysis.audit(trial.collect(spec, Program(wrong_test=True)))
    rejected = analysis.audit(trial.collect(spec, Program(unchanged=True)))
    no_pick = analysis.audit(trial.collect(spec, Program(no_choice=True)))
    guarded = analysis.audit(trial.collect(spec, Program(wrong_guard=2)))
    assert not guarded["rule"]["complete"]
    rows = [win, lost, rejected, no_pick, guarded]
    total = analysis.total(rows, "rule")
    assert total["calls"] == 3 * 73 + 21
    assert total["complete"] == 2 and total["support"] == 1
    assert total["nominees_lost"] == 1
    c = analysis.comparison(rows, "fixed")
    assert c["left_only"] == 1 and c["right_only"] == 0 and c["neither"] == 4
    assert analysis.comparison(rows, "repeat")["same"] == 3
    assert analysis.paired_test(14, 0)["two_sided"] == 2 / 2**14
    row = trial.collect(spec, Program())
    row["decision"]["reports"]["rule"]["level"] = 0
    with pytest.raises(ValueError, match="larger assertion"):
        analysis.audit(row)


def test_adversarial_unobserved_counts(trial, spec):
    analysis = import_module("physical_study")
    row = trial.collect(spec, Program())
    subset = [b for p, b in row["log"] if p == "fixed"]
    limits = row["decision"]["limits"]
    guards = dict.fromkeys(range(8), True)
    analysis.bounds("fixed", subset, [3] * 8, limits, guards, 0)
    with pytest.raises(ValueError, match="missing"):
        analysis.bounds("fixed", subset, [3] * 8, limits, guards, 1)
    with pytest.raises(ValueError, match="missing"):
        analysis.bounds("fixed", subset[:-1], [3] * 8, limits, guards, 0)
    with pytest.raises(ValueError, match="larger"):
        analysis.bounds("fixed", subset[:-1], [3] * 8, limits, guards, -1)


def test_pairing_counts(trial):
    analysis = import_module("physical_study")
    assert analysis.difference([False, True], [True, False]) == {
        "both": 0,
        "neither": 0,
        "left_only": 1,
        "right_only": 1,
    }
    with pytest.raises(ValueError):
        analysis.difference([], [False])
    with pytest.raises(ValueError):
        analysis.summarize([], {})
