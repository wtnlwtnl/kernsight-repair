"""Validate the external matched-trial interface, including inconclusive decisions."""

from __future__ import annotations

import csv
import json

import pytest

from kernsight.cli import main
from kernsight.scope import ARM, HEADER, review


def make(path, *, audit=True, singleton=False, veto=False, unclear=False):
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        for i in range(20 if audit else 10):
            # For the ambiguous example, neither singleton reaches nine.
            # A passing on two distinct blocks makes AB jointly inconclusive.
            a = (40, 40) if singleton or (unclear and i < 2) else (90, 55)
            times = [(90, 90), a, (55, 90), (50, 50)]
            for m in range(2 if singleton and i >= 10 else 4):
                ok = int(not (veto and i == 15 and m == (1 if singleton else 3)))
                w.writerow(("screen" if i < 10 else "audit", i, ARM[m], *times[m], ok))


def test_scope_records_less_than_four_when_audit_is_singleton(tmp_path):
    p = tmp_path / "in.csv"
    make(p, singleton=True)
    info = review(p, (60, 60))
    assert info["status"] == "timing_confirmed"
    assert info["selected"] == "A"
    assert info["observed_executions"] == 60
    assert info["screen"]["AB"]["joint_support"] == 0
    assert info["pruned_replay_executions"] < 60
    assert info["checks"] is None
    make(p, singleton=True, veto=True)
    assert review(p, (60, 60))["status"] == "audit_failed"


def test_scope_does_not_rescue_abstention(tmp_path):
    p = tmp_path / "in.csv"
    make(p, audit=False, unclear=True)
    result = review(p, (60, 60))
    assert result["status"] == "abstain"
    assert result["screen"]["AB"]["joint_support"] == 8
    make(p, unclear=True)
    with pytest.raises(ValueError):
        review(p, (60, 60))


def test_scope_disallows_cross_request_and_bad_inputs(tmp_path):
    p = tmp_path / "in.csv"
    make(p)
    ok = p.read_text()
    for a, b in [
        ("audit,10,", "audit,0,"),
        ("screen,0,A,", "screen,0,B,"),
        ("screen,0,A,90,55,1", "screen,0,A,90,55,yes"),
        ("90,90,1", "90,90,0"),
        ("screen,1,", "screen,01X,"),
        ("90,55", "0,55"),
        ("request", "sample"),
    ]:
        assert a in ok
        p.write_text(ok.replace(a, b))
        with pytest.raises(ValueError):
            review(p, (60, 60))
    make(p, audit=False)
    assert review(p, (60, 60))["status"] == "needs_audit"


def test_scope_checks_look_at_the_confirmed_arm_only(tmp_path, capsys):
    p = tmp_path / "in.csv"
    checks = tmp_path / "checks.csv"
    head = "check,arm,current_pass,candidate_pass\n"
    make(p)
    for body in ("", "edge,B,1,1", "edge,AB,0,1", "edge,AB,1,1\nedge,AB,1,0"):
        checks.write_text(head + body)
        with pytest.raises(ValueError):
            review(p, (60, 60), checks=checks)
    checks.write_text(head + "edge,AB,1,0\nbasic,AB,1,1")
    main(["scope", "--csv", str(p), "--checks", str(checks), "--limits-ms", "0.00006", "0.00006"])
    result = json.loads(capsys.readouterr().out)
    assert result["selected"] == "AB"
    assert result["status"] == "behavior_loss"
    assert result["checks"] == {"tested": 2, "lost": ["edge"]}
    checks.write_text(head + "basic,AB,1,1")
    assert review(p, (60, 60), checks=checks)["status"] == "observed_checks_pass"
    with pytest.raises(SystemExit):
        main(["scope", "--csv", str(p), "--out", str(p), "--limits-ms", "60", "60"])
