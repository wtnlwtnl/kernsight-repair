from __future__ import annotations

from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("schedule_trial")


@pytest.fixture
def case():
    return {
        "index": 21,
        "arm": 17,
        "edit": [0, 1, 3, 4],
        "current": 0,
        "old": 27,
        "limits": [150] * 6,
        "statement": 501,
    }


@pytest.mark.parametrize("mask", [16, 17])
def test_work_and_correspondence(trial, case, mask):
    case["arm"] = mask
    assert set(trial.positions(case)) == set(trial.PERIODS)
    assert len(set(trial.inputs(case))) == 64 and min(trial.inputs(case)) >= 2**64
    jobs = {k: list(trial.calls(case, k)) for k in trial.PERIODS}
    for name, xs in jobs.items():
        count = 16 if name.startswith("full") else len(trial.common(case))
        assert len(xs) == len(set(xs)) == count * 64
        size = trial.GROUPED.get(name, 64)
        for start in range(0, len(xs), size):
            chunk = xs[start : start + size]
            assert len({m for j, m in chunk}) == 1
            assert [j for j, m in chunk] == list(range(chunk[0][0], chunk[0][0] + size))
    for i in range(64):
        full = [m for j, m in jobs["full1"] if j == i]
        assert len(full) == 16
        for name in trial.GROUPED:
            keep = full if name.startswith("full") else [m for m in full if m in trial.common(case)]
            assert [m for j, m in jobs[name] if j == i] == keep
    with pytest.raises(ValueError):
        list(trial.calls(case, "other"))


@pytest.fixture
def record(monkeypatch, case, trial):
    class Fake:
        def __init__(self, store, token):
            assert token in trial.inputs(case)

        def read(self, assignment):
            return (10 if assignment == 17 else 100,) * 6, True

    monkeypatch.setattr(trial.db, "Request", Fake)
    data = trial.execute(None, case)
    for row in data["periods"]:
        row["wall"] = 10**8
    return data


def test_reconstruction(trial, case, record):
    d = trial.parse(record, case)
    for rows in d.values():
        assert len(rows) == 64
        assert all(set(r.order) == {0, 1, 16, 17} and r.elapsed[17] == (10,) * 6 for r in rows)
    e = record["periods"][0]
    e["errors"] = [next(i for i, m in enumerate(e["order"]) if m % 64 == 1)]
    out = trial.parse(record, case)
    assert sum(not r.valid[1] for r in out[e["name"]]) == 1


@pytest.mark.parametrize(
    "field", ["name", "ticket", "order", "control", "missing", "duration", "wall"]
)
def test_integrity(trial, case, record, field):
    p = record["periods"][0]
    if field == "name":
        p["name"] = record["periods"][1]["name"]
    if field == "ticket":
        record["tokens"][0] += 1
    if field == "order":
        p["order"][0] = p["order"][1]
    if field == "control":
        p["errors"] = [next(i for i, m in enumerate(p["order"]) if m % 64 == 0)]
    if field == "missing":
        p["elapsed"][0].pop()
    if field == "duration":
        p["elapsed"][0][0][3] = 0
    if field == "wall":
        p["wall"] = 1
    with pytest.raises(ValueError):
        trial.parse(record, case)


def test_exact_periods(trial, case, record):
    study = import_module("schedule_study")
    data = trial.parse(record, case)
    res = study.row(case, record, data)
    assert res["calls"] == 80 * 64
    assert all(res[key + "_five"] for key in trial.PERIODS)
    rows = data["dedicated"]
    for i, r in enumerate(rows):
        rows[i] = trial.pilot.Block(
            r.token, r.order, {**r.elapsed, 17: (100,) * 6 if i < 32 else (40,) * 6}, r.valid
        )
    verdict = study.verdict(case, rows)
    assert verdict["statement_reason"] == "tie"
    assert verdict["statement_hits"] == 32
    r = rows[0]
    rows[0] = trial.pilot.Block(r.token, r.order, {**r.elapsed, 17: (40,) * 6}, r.valid)
    assert study.verdict(case, rows)["statement"]
    rows[0] = trial.pilot.Block(r.token, r.order, r.elapsed, {**r.valid, 17: False})
    assert study.verdict(case, rows)["statement_reason"] == "veto"


def test_exact_thresholds(trial, case):
    study = import_module("schedule_study")
    assert study.under(145, 150, 500) and not study.under(146, 150, 500)

    def item(t, success, first):
        order = trial.common(case)
        times = {m: (100,) * 6 for m in order}
        times[17] = (success,) * 6
        times[1] = (first,) * 6
        return trial.pilot.Block(t, order, times, dict.fromkeys(order, True))

    rows = [item(i, 75, 85) for i in range(64)]
    ans = study.verdict(case, rows)
    assert ans["anchor"] and not ans["five"] and ans["endpoint"] == 500
    assert study.verdict(case, [item(i, 74, 85) for i in range(64)])["five"]
    assert not study.verdict(case, [item(i, 74, 84) for i in range(64)])["five"]
    bad = [item(i, 20, 86) for i in range(64)]
    for i, r in enumerate(bad[:32]):
        bad[i] = trial.pilot.Block(r.token, r.order, r.elapsed, {**r.valid, 1: False})
    assert not study.verdict(case, bad)["five"]


def test_replicate_is_secondary(trial, case, record):
    study = import_module("schedule_study")
    data = trial.parse(record, case)
    a = study.row(case, record, data)
    b = {**a, "full1_statement": False, "replicate_statement": False}
    c = {**a, "full8_statement": False}
    group = [a, b, c, c]
    summary = study.describe(group)
    x = summary["statement"]
    assert (x["corrected"], x["broken"]) == (1, 2)
    assert x["disagreement"]["replicate"] == 1
    assert summary["replicate_target"]["corrected"] == 0
    assert summary["replicate_target"]["broken"] == 3
