"""Synthetic clocks and checks of the prospective randomized physical design."""

from __future__ import annotations

from collections import Counter
from importlib import import_module
from itertools import cycle, permutations
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return import_module("retained_trial")


def sample(m=0):
    return {
        "index": 3,
        "pair": 0,
        "columns": [0, 1, 2, 3],
        "calls": [50, 80, 75, 200],
        "positions": [2, 0, 1],
        "m": m,
        "e": 4,
        "flags": [],
    }


class Fake:
    oracle = None

    def db(self, flags):
        return flags


def synthesize(trial, mp, profile, bit=1, scenario="cross"):
    rnd = cycle([0, 1, 1, 1, 0])
    mp.setattr(trial.secrets, "randbits", lambda n: next(rnd))
    mp.setattr(trial.bal, "events", lambda oracle, i, n, t, edge: [i])

    def timed(f, stage):
        j = stage[0]
        if j == 2:
            v = 220 if f & 4 else 720
        else:
            v = (
                140
                if f & (1 << j) or scenario == "quiet" or (scenario == "solo" and j == 1)
                else 740
            )
        return [v * 1100, v * 1000]

    mp.setattr(trial.bal, "timed", timed)
    result = {"spec": profile, "bit": bit, "periods": []}
    for t in trial.arm_order(profile, bit):
        tape = trial.Tape(profile, t, store=Fake())
        outcome = trial.run(tape)
        result["periods"].append({"decision": outcome.summary(), "log": tape.log})
    return result


@pytest.mark.parametrize("m", [0, 4, 8, 12])
def test_crossing_and_single_nomination(trial, monkeypatch, m):
    spec = sample(m)
    record = synthesize(trial, monkeypatch, spec)
    speedup, baseline = trial.replay(spec, record)
    assert speedup.alarm == baseline.alarm == m + 8
    assert set(speedup.rank[:2]) == {1, 2}
    assert set(speedup.confirm) == {6} and len(speedup.confirm[6]) == 13
    assert len(speedup.held[6][0]) == 32
    assert len(speedup.reports) == 6
    for key in ("pool", "raw"):
        assert speedup.reports[key + "/rule"].radius_bp >= 500
        assert speedup.reports[key + "/fixed"].nominal.level == 0
        assert speedup.reports[key + "/switch"].nominal.level == 0
        assert baseline.reports[key + "/fixed"].nominal.level == 2
    changed = synthesize(trial, monkeypatch, spec, 0, "solo")
    first, last = trial.replay(spec, changed)
    for row in (first, last):
        assert row.reports["pool/rule"].nominal.plan.rule.default == 2
        assert len(row.confirm[2]) == 26
        assert set(row.held) == {2, 6}


def test_inactive_periods_and_no_sham_treatment(trial, monkeypatch):
    spec = sample(24)
    rec = synthesize(trial, monkeypatch, spec, None)
    (sham,) = trial.replay(spec, rec)
    assert sham.alarm is None and not sham.held and not sham.screen
    assert len(sham.history) == 24
    quiet = sample(12)
    rec = synthesize(trial, monkeypatch, quiet, scenario="quiet")
    for r in trial.replay(quiet, rec):
        assert r.alarm is None and set(r.held) == {6}
        assert not r.ready and not r.nominated
    with pytest.raises(ValueError):
        trial.arm_order(spec, 0)


def test_timing_ledger_refuses_to_impute_a_missing_measurement(trial, monkeypatch):
    s = sample()
    r = synthesize(trial, monkeypatch, s)
    row = next(x for x in r["periods"][0]["log"] if x[0] == "confirm")
    row[3] = None
    with pytest.raises(ValueError):
        trial.replay(s, r)
    row[3] = 1
    row[-1].pop()
    with pytest.raises(ValueError):
        trial.replay(s, r)


def test_masks_have_same_work_and_differ_only_in_index_c(trial):
    for positions in permutations(range(3)):
        s = sample()
        s["positions"] = list(positions)
        a, b = trial.ab(s)
        assert trial.schema(s, -1, True) == trial.schema(s, -1, False)
        assert trial.schema(s, -1, True) ^ trial.schema(s, a | b, False) == 16
        for v in trial.VIEWS:
            assert trial.schema(s, v, False) ^ trial.schema(s, v, True) == 4
        for t in (0, 1):
            assert len({trial.schema(s, v, bool(t)) for v in trial.VIEWS}) == 7
            assert trial.schema(s, 0, bool(t)) ^ trial.schema(s, a, bool(t)) == 1
            assert trial.schema(s, 0, bool(t)) ^ trial.schema(s, b, bool(t)) == 2


def test_all_28_unordered_pairs_and_28_controls(trial):
    rows = trial.roster(ROOT / "results")
    assert len(rows) == 140 and len({(s["m"], s["pair"]) for s in rows}) == 140
    assert Counter(v["m"] for v in rows) == dict.fromkeys((0, 4, 8, 12, 24), 28)
    for q in rows:
        assert q["e"] not in q["columns"] and all(0 < x <= 4096 for x in q["calls"])


def test_primary_test_for_all_possible_gain_counts(trial):
    from fractions import Fraction

    study = import_module("retained_study")
    for n in range(113):
        assert study.mixture(n, 0) == Fraction(2 ** (n + 1) - 1, n + 1)
        assert study.mixture(0, n) == Fraction(1, n + 1)
        assert study.mixture(10, n) > 0
    assert study.mixture(7, 0) > 20 and study.mixture(6, 0) < 20
    assert study.mixture(1, 1) == Fraction(2, 3)
    with pytest.raises(ValueError):
        study.mixture(1, -1)


@pytest.mark.parametrize("mode", ["cross", "solo", "quiet"])
def test_full_assessment_and_exhaustive_table(trial, monkeypatch, mode):
    study = import_module("retained_study")
    s = sample(8)
    record = synthesize(trial, monkeypatch, s, 1, mode)
    periods = [
        study.period(r, d) for r, d in zip(trial.replay(s, record), record["periods"], strict=True)
    ]
    expected = mode == "cross"
    assert periods[0]["methods"]["pool/rule"].get("endpoint", False) == expected
    assert periods[0]["wall"]["five"] == periods[0]["thread"]["five"] == expected
    assert not periods[1]["methods"]["pool/rule"].get("endpoint")
    assert not periods[1]["wall"]["five"]
    if expected:
        assert periods[0]["methods"]["raw/rule"]["supported"]
        assert not periods[0]["methods"]["pool/fixed"]["supported"]
        assert periods[1]["methods"]["pool/fixed"]["supported"]
        sham = sample(24)
        r = synthesize(trial, monkeypatch, sham, None)
        sh = study.period(trial.replay(sham, r)[0], r["periods"][0])
        rows = [
            {
                "spec": x,
                "results": [sh] if x["m"] == 24 else (periods if x["pair"] % 2 else periods[::-1]),
            }
            for x in trial.roster(ROOT / "results")
        ]
        report = study.aggregate(rows)
        assert report["primary"]["gains"] == 112 and report["primary"]["losses"] == 0
        assert report["primary"]["order"]["treatment_first"]["n"] == 56
        assert report["treatment"]["methods"]["pool/rule"]["pairs_with_three"] == 28
        assert report["sham"]["early"] == 0
        with pytest.raises(ValueError):
            study.aggregate(rows[1:])


def test_full_crossing_must_ignore_the_third_stage(trial):
    study = import_module("retained_study")
    for a, b in permutations((1, 2, 4), 2):
        c = 7 ^ a ^ b
        for i, j in ((a, b), (b, a)):
            expected = trial.deadlines.Rule(3, i | j, ((i | c, i), (j | c, j)))
            assert study.correct_map(expected, a, b)
            wrong = trial.deadlines.Rule(3, i | j, ((i, i), (j | c, j)))
            assert not study.correct_map(wrong, a, b)
            fixed = trial.deadlines.Rule(3, i | j)
            assert not study.correct_map(fixed, a, b)
