from __future__ import annotations

from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("grouping_trial")


@pytest.mark.parametrize("mask", [32, 9])
def test_five_period_schedules(mask, trial):
    case = {"index": 28, "arm": mask}
    assert min(trial.inputs(case)) >= 2**64
    assert len(set(trial.inputs(case))) == 128 and set(trial.positions(case)) == set(trial.PERIODS)
    orders = {}
    for name in trial.PERIODS:
        pairs = list(trial.calls(case, name))
        cols = set(trial.cat.FULL if name.startswith("full") else trial.prior.common(case))
        assert len(pairs) == len(cols) * 128
        assert set(pairs) == {(i, m) for i in range(128) for m in cols}
        orders[name] = [[m for j, m in pairs if i == j] for i in range(128)]
        run = 128 if name == "dedicated" else 8 if name.endswith("_g") else 1
        assert sum(1 for j, m in pairs[:run] if m == pairs[0][1]) == run
        assert pairs[run][1] != pairs[0][1]
    assert orders["full_i"] == orders["full_g"]
    assert orders["small_i"] == orders["small_g"]
    for i in range(128):
        assert [m for m in orders["full_i"][i] if m in trial.prior.common(case)] == orders[
            "small_i"
        ][i]


def test_schedule_replay(trial, monkeypatch):
    case = {"index": 23, "arm": 3, "mode": "joined", "old": 255, "current": 0}

    class Fake:
        def __init__(self, store, mode, t):
            self.x = t

        def read(self, flag):
            return (flag + 1, self.x) + (1,) * 6, flag != 2

    monkeypatch.setattr(trial.db, "Request", Fake)
    doc = trial.execute(case, None)
    periods = trial.parse(doc, case)
    for rows in periods.values():
        assert all(not r.valid[2] and r.elapsed[2][:2] == (3, r.token) for r in rows)
    entry = doc["periods"][0]
    entry["order"][:2] = entry["order"][:2][::-1]
    with pytest.raises(ValueError, match="order"):
        trial.parse(doc, case)


def test_randomization_and_direction(trial):
    study = import_module("grouping_study")
    assert study.paired_test(5, 0)["two_sided"] == 2 / 32
    assert study.paired_test(2, 1)["two_sided"] == 1
    assert study.paired_test(0, 0)["two_sided"] == 1
    assert study.paired_test(1, 7)["two_sided"] == 18 / 256
    with pytest.raises(ValueError):
        study.paired_test(-1, 0)
    rows = []
    for d, i, g in (
        (True, True, False),
        (False, True, False),
        (False, True, False),
        (True, False, False),
    ):
        flags = [d, d, d, i, g]
        row = {name + "_statement": v for name, v in zip(trial.PERIODS, flags)}
        row.update({name + "_statement_reason": "ok" for name in trial.PERIODS})
        rows.append(row)
    x = study.endpoint(rows, "statement")
    assert (x["corrected"], x["broken"], x["both_differ"]) == (2, 1, 1)
    assert x["across_panels"] == {"i": 3, "g": 2}
