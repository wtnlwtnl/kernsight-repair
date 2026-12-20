from __future__ import annotations

import importlib
from collections import Counter
from pathlib import Path

import pytest

from kernsight import sakila as db
from kernsight.access_paths import Paths
from kernsight.jobs import Observation, detect


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("path_trial")


def obs(slot=0, duration=10):
    row = [10] * 6
    row[slot] = duration
    return Observation(tuple(row), (1,) * 6)


def test_persistent_loss_and_latency_must_align():
    prior = [4, 0, 0, 0, 0, 0]
    absent = [0] * 6
    plans = [prior] * 16 + [absent] * 4
    calls = [obs()] * 16 + [obs(1, 20)] * 2 + [obs(0, 20)] * 2
    chart = Paths(calls, plans)
    assert chart.first("lost") == chart.first("any") == 17
    assert chart.first("time") == detect(calls, monitor_components=True).index == 17
    assert chart.first() == 19
    assert Paths(calls[:19], plans[:19]).first() is None
    rank = chart.propose(19, [0, 1, 2, 4])
    assert rank.orders["plan"] == (2, 0, 1, 4)
    assert rank.orders["time"] == (0, 1, 2, 4)
    assert rank.losses[0] == 4
    assert rank.target.limits == (15,) * 6
    # Aggregate excess also licenses a two-request loss on a different query.
    assert Paths([obs()] * 16 + [obs(1, 100)] * 4, plans).first() == 17


def test_ignore_temporary_or_nonpersistent_changes():
    empty = [0] * 6
    a = [1, 0, 0, 0, 0, 0]
    b = [2, 0, 0, 0, 0, 0]
    rows = [obs()] * 16 + [obs(0, 100)] * 2
    assert Paths(rows, [a] * 15 + [empty] * 3).first() is None
    assert Paths(rows, [[3] + [0] * 5] * 16 + [a, b]).first() is None
    change = Paths(rows, [empty] * 16 + [a, a])
    assert change.first("any") == 17 and change.first() is None
    with pytest.raises(ValueError):
        change.propose(18, [0, 1])
    with pytest.raises(ValueError):
        change.propose(17, [0, 0])
    with pytest.raises(ValueError):
        Paths(rows, [[64] * 6] * 18)
    with pytest.raises(ValueError):
        Paths(rows, [[0] * 6] * 17)


def test_access_schedule(study):
    cases, control = study.census()
    assert Counter((s["sham"], s["hot"]) for s in cases) == {
        (False, False): 960,
        (False, True): 64,
        (True, False): 64,
        (True, True): 64,
    }
    assert Counter(s["old"] for s in control) == {i: 4 for i in range(64)}
    for s in cases:
        states = {study.ct.assigned(s, m) for m in study.domain(s)}
        assert len(states) == (1 if s["sham"] else 16)
        assert s["old"] in states and s["current"] in states


def test_projection_and_live_binding(study, monkeypatch, tmp_path):
    if not hasattr(db.sqlite3.Connection, "serialize"):
        pytest.skip("SQLite in-memory serialization is optional")
    fake = tmp_path / "test"
    fake.write_bytes(b"")
    with pytest.raises(ValueError, match="Unrecognized"):
        db.Store(fake)
    tables = {
        "film_actor": [(8, 1), (9, 1)],
        "film_category": [(1, 2)],
        "inventory": [(3, 1), (4, 1), (5, 10)],
        "rental": [(6, 3, 7), (7, 4, 7)],
        "payment": [(1, 7, 6), (2, 7, None)],
    }
    monkeypatch.setattr(db, "source", lambda _: tables)
    with db.Store(fake) as st:
        assert st.reference.expected((1, 2, 1, 3, 7, 7)) == (
            (2, 17),
            (2, 7),
            (2, 14),
            (1, 7),
            (2, 2),
            (1, 3),
        )
        assert st.reference.hot[2] == [1]
        assert all(map(all, study.smoke(st)))
        with pytest.raises(db.sqlite3.OperationalError):
            st.db(1).execute("DELETE FROM rental")
        with pytest.raises(ValueError):
            st.db(64)


def test_complete_and_corrupted_transcripts(study, monkeypatch):
    class Fake:
        def db(self, state):
            return state

    class Request:
        def __init__(self, store, t, hot=False):
            self.t = t

        def plans(self, state):
            return [state & 8] + [0] * 5, 1

        def read(self, state):
            return ((10 if state & 8 else 100,) + (10,) * 5, True)

    monkeypatch.setattr(db, "Request", Request)
    s = {
        "index": 0,
        "old": 15,
        "current": 0,
        "edit": [0, 1, 2, 3],
        "hot": False,
        "sham": False,
        "change": 22,
    }
    rec = study.episode(Fake(), s)
    chart, result, dense, held, extra = study.replay(s, rec, Fake())
    assert (chart.first(), result.retained, rec["final"]) == (23, 8, [8, 8])
    assert (len(dense), len(held), len(extra)) == (29, 64, 64)
    rec["restricted"][0][0] += 1
    with pytest.raises(ValueError):
        study.replay(s, rec)
    s.update(current=15, sham=True)
    rec = study.episode(Fake(), s)
    assert study.replay(s, rec)[1] is None
    rec["answer"] = {}
    with pytest.raises(ValueError, match="Unexpected"):
        study.replay(s, rec)
