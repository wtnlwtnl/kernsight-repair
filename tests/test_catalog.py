from __future__ import annotations

import importlib
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from kernsight import catalog as db
from kernsight import range_dispatch as rd
from kernsight.jobs import Observation
from kernsight.minimal import Target


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("catalog_trial")


def test_require_pinned_source(tmp_path):
    f = tmp_path / "store.sqlite"
    f.write_bytes(b"test")
    with pytest.raises(ValueError, match="Unrecognized"):
        db.Store(f)
    assert f.read_bytes() == b"test"


def test_schedules(study):
    specs = study.census()
    assert Counter((s["mode"], s["sham"]) for s in specs) == {
        (m, f): 32 if f else 256 for m in ("direct", "joined") for f in (True, False)
    }
    for s in specs:
        assert study.assigned(s, 0) == s["current"]
        assert study.assigned(s, 255) == s["old"]
        assert len({study.assigned(s, k) for k in range(256)}) == (1 if s["sham"] else 256)


class Dummy:
    def __init__(self, case):
        self.active = 0
        self.case = case
        self.events = []

    def activate(self, m):
        self.active = m

    def measure(self, t, edge):
        self.events.append((t, self.active))
        if self.case == "crash" and t == 6:
            raise RuntimeError("interrupted")
        changed = self.active == 3
        return (10 if changed else 100,) * 3, (
            "miss" if self.case == "bad" and changed and edge else "ok"
        )


@pytest.mark.parametrize(
    "mode,retained,code",
    [("good", 3, "retained"), ("bad", 0, "behavior"), ("none", 0, "missing_checks")],
)
def test_guard_and_exact_recovery(mode, retained, code):
    server = Dummy(mode)
    log = []
    params = (
        Target((30, 30, 30), (0, 1)),
        (0, 1, 2),
        tuple(range(29)),
        () if mode == "none" else (-1, -2),
    )
    result = rd.transact(server, 0, int, *params, record=lambda e, r: log.append((e, r)))
    assert result.retained == server.active == retained
    assert result.reason == code and result.nominee == 3
    assert len(server.events) == result.cost + 2 * result.panel
    assert result.cost < result.full_cost <= 73
    assert rd.replay(params[1], params[0], *params[2:], log) == result
    with pytest.raises(ValueError):
        rd.replay(params[1], params[0], *params[2:], log[:-1])
    with pytest.raises(ValueError):
        rd.replay(params[1], params[0], *params[2:], log + log[:1])


def test_private_binding_restored_on_error():
    server = Dummy("crash")
    with pytest.raises(RuntimeError, match="interrupted"):
        rd.transact(server, 0, int, Target((30, 30, 30), (0, 1)), (0, 1, 2), range(29), (-1, -2))
    assert server.active == 0


def test_previous_plan_attributes_wait_to_a_different_index():
    old = (100,) * 8
    trace = [Observation(old, (1,) * 8)] * 20
    trace += [Observation((1000, *old[1:]), (1,) * 8)] * 2
    diag = db.diagnose(trace, [((128,) + (0,) * 7, (0,) * 8)] * 2)
    assert diag.alarm == 21
    assert diag.orders["plan"][0] == 7
    assert diag.orders["time"][0] == 0
    assert diag.orders["static"][0] == 7
    assert db.diagnose(trace[:-1], []).alarm is None


class MockStore:
    def __init__(self):
        self.dbs = [object() for _ in range(256)]
        self.oracle = SimpleNamespace(request=lambda x: x)

    def db(self, m):
        return self.dbs[m]

    def plans(self, mode, flags, x):
        return [flags & (1 << i) for i in range(8)]


class MockRequest:
    def __init__(self, store, mode, seed, edge=False):
        self.seed = seed

    def read(self, flags):
        # Slot 0 slows down. Slot 7 improves. Both changes are observable.
        return (10 if flags & 1 else 1000, *(10,) * 6, 40 if flags & 128 else 10), True


def test_live_record_never_depends_on_dense_or_held_rows(study, monkeypatch):
    monkeypatch.setattr(db, "Request", MockRequest)
    store = MockStore()
    spec = next(s for s in study.schedule() if s["old"] == 255 and not s["sham"])
    doc = study.episode(spec, store)
    diag, result, rows, held = study.parse(doc, spec, store)
    assert diag.orders["plan"][0] == 0
    assert result.retained == 1 and doc["final"] == [1, 1]
    assert len(rows) == 29 and len(held) == 100
    doc["dense"][0][2][1][0] = 789
    doc["held"][0][2][0][0] = 457
    assert study.parse(doc, spec)[1] == result
    doc["held"][2] = doc["held"][1]
    with pytest.raises(ValueError):
        study.parse(doc, spec)
    unchanged = next(s for s in study.schedule() if s["sham"])
    no_change = study.episode(unchanged, store)
    assert study.parse(no_change, unchanged, store)[1] is None
    no_change["final"][0] = 1
    with pytest.raises(ValueError):
        study.parse(no_change, unchanged)


def test_full_catalog_readout_all_policies(study, monkeypatch):
    analyze = importlib.import_module("catalog_study")
    monkeypatch.setattr(db, "Request", MockRequest)
    store = MockStore()
    guards = dict.fromkeys(study.FULL, True)
    spec = next(s for s in study.schedule() if s["old"] == 255 and not s["sham"])
    doc = study.episode(spec, store)
    evidence = study.parse(doc, spec)
    rows = list(analyze.outcomes(spec, doc, guards, evidence))
    assert {r["method"] for r in rows} == set(analyze.METHODS)
    assert all(r["minimal"] and r["arm"] == 1 and r["cost"] <= 80 for r in rows)
    assert all(r["changed_assessment"] is False for r in rows)
    summary = analyze.summarize(rows)
    assert summary["trace"]["held_calls"] == 3800 and summary["trace"]["covered_plan"] == 1
    assert summary["decisions"]["live"]["positive"] == 1
    # Keep all votes at 20, but invalidate the nominee on a later held request.
    evidence[-1][-1].valid[1] = False
    other = list(analyze.outcomes(spec, doc, guards, evidence))
    assert all(r["invalid"] and r["arm"] == 1 and r["minimal20"] for r in other)
