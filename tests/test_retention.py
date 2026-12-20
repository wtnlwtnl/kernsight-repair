"""Fresh workloads, boundaries and the conjunction of several marginal decisions."""

import importlib
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import pytest

from kernsight import retention as rules
from kernsight.sql_checks import digest
from kernsight.sql_guards import LEFT, MINMAX

Cost = rules.Cost


def measured():
    return {
        "base": Cost(4, 6),
        "candidate": Cost(18, 2),
        "2": Cost(12, 3),
        "3": Cost(6, 9),
        "guard": Cost(4, 3),
    }


def test_matched_contracts():
    t = measured()
    assert all(rules.contrasts(MINMAX, t).values())
    # Stage Q and the whole job use the parent. P uses installed.
    passes = lambda v: rules.meets(t["base"], t["candidate"], v)
    assert passes(Cost(6, 9)).recovery
    assert not passes(Cost(6, 9)).retention
    assert passes(Cost(6, 3)).retention
    assert not passes(Cost(6, 4)).retention
    assert not passes(Cost(7, 1)).recovery
    assert not passes(Cost(6, 10)).job
    assert not passes(Cost(6, 10)).saving


def test_invalid_never_counts_as_miss():
    for value in (True, 0, -1, 2.5):
        with pytest.raises(ValueError):
            Cost(4, value)
    for arm in ("guard", "candidate", "base", "2", "3"):
        row = measured()
        row[arm] = None
        with pytest.raises(ValueError):
            rules.contrasts(MINMAX, row)
        del row[arm]
        with pytest.raises(ValueError):
            rules.contrasts(MINMAX, row)
    v = rules.conjunction(MINMAX, "confirm", [measured()] * 15 + [None])
    assert min(v["support"].values()) == 15
    assert v["valid"] == 15
    assert not v["conjunction"]


def test_no_binding_for_excluded_A():
    with pytest.raises(ValueError):
        rules.contrasts(MINMAX, measured() | {"1": Cost(1, 1)})
    case = {a: measured()[a] for a in rules.VERSIONS[LEFT]}
    assert rules.contrasts(LEFT, case) == {"G_retains": True}
    with pytest.raises(ValueError):
        rules.conjunction(LEFT, "confirm", [case] * 17)


def test_separate_majorities_do_not_imply_joint_majority():
    variants = [
        ("guard", Cost(3, 4)),
        ("2", Cost(4, 3)),
        ("3", Cost(13, 5)),
        ("3", Cost(4, 3)),
    ]
    rows = [measured() | {arm: x} for arm, x in variants for _ in range(4)]
    r = rules.conjunction(MINMAX, "confirm", rows)
    assert r["joint"] == 0
    assert min(r["support"].values()) == max(r["support"].values()) == 12
    assert r["conjunction"]
    rows[-1] = rows[0]
    assert not rules.conjunction(MINMAX, "confirm", rows)["conjunction"]


def test_held_assessment():
    ok = measured()
    no = ok | {"2": Cost(3, 3)}
    assert rules.conjunction(MINMAX, "assess", [ok] * 11 + [no] * 9)["conjunction"]
    assert not rules.conjunction(MINMAX, "assess", [ok] * 10 + [no] * 10)["conjunction"]


def test_fresh_queries():
    seen = set()
    calls = Counter()
    for name, phase, i, versions, ops in rules.requests():
        assert set(versions) == set(rules.VERSIONS[name])
        assert {q.label for q in ops} == {"Q", "P"}
        group = tuple(sorted((q.setup, q.query) for q in ops))
        assert group not in seen
        seen.add(group)
        calls[name, phase] += len(versions)
    assert len(seen) == 72
    assert calls == {
        (MINMAX, "confirm"): 80,
        (LEFT, "confirm"): 48,
        (MINMAX, "assess"): 100,
        (LEFT, "assess"): 60,
    }


def test_fresh_output_reference():
    for _, _, _, _, ops in rules.requests():
        for op in ops:
            with closing(sqlite3.connect(":memory:")) as db:
                db.executescript(op.setup)
                out = db.execute(op.query).fetchall() * op.repeats
            assert (len(out), digest(out)) == (op.count, op.digest)


def test_launch_order(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    trial = importlib.import_module("guarded_trial")
    observed = {}
    for (case, phase, i, arm, stage, h), op in trial.schedule():
        assert stage == op.label
        request = (case, phase, i)
        observed.setdefault(request, {}).setdefault(arm, []).append((stage, h))
    for (case, _, _), versions in observed.items():
        assert set(rules.VERSIONS[case]) == set(versions)
        assert len({tuple(v) for v in versions.values()}) == 1
    assert len(observed) == 72


def study_module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("guarded_study")


def test_missing_counter_not_a_timing_veto(monkeypatch):
    report = study_module(monkeypatch)
    row = {a: {"Q": {"time": c.q}, "P": {"time": c.p}} for a, c in measured().items()}
    assert report.measure(row, "time") == measured()
    assert report.measure(row, "vm_steps") is None
    row["2"]["Q"] = None
    assert report.measure(row, "time") is None
    del row["3"]["P"]
    with pytest.raises(ValueError):
        report.measure({"3": row["3"]}, "time")


def test_paired_ratios_do_not_divide_the_medians(monkeypatch):
    report = study_module(monkeypatch)
    rows = [
        measured() | {"candidate": Cost(q, 2), "2": Cost(g, 4)}
        for q, g in [(2, 2), (12, 7), (60, 3), (12, 7)] * 4
    ]
    result = report.summarize(MINMAX, "confirm", rows)
    b = result["versions"]["2"]
    assert b["installed_over_arm"][1] == 12 / 7
    assert result["versions"]["candidate"]["median"][1] / b["median"][1] != 12 / 7


def test_preexisting_failure_is_not_preserved(monkeypatch):
    report = study_module(monkeypatch)
    query = {
        "example": {"guard": "1"},
        "checks": {"directed": {"guard": {"status": {"pass": 1}}}},
        "replicated": True,
        "totals": {"guard": {"pass": 9, "different": 1}},
        "novel": {"guard": 0},
    }
    t = {"scripts": 1, "outcomes": {"preserved": 1}}
    flags = report.integrity(query, t)
    assert flags["directed_pass"] and flags["suite_preserved"]
    assert not flags["finite_pass"]
    del query["totals"]["guard"]["different"]
    assert report.integrity(query, t)["finite_pass"]
    t["outcomes"] = {"no-comparator": 1}
    assert not report.integrity(query, t)["finite_pass"]
