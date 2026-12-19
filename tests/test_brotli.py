import copy
from pathlib import Path

import pytest

from kernsight.resources import EncodingTarget, onset


def test_size_and_latency_objective():
    t = EncodingTarget(79)
    assert not t.timely((100, 100), (80, 100))
    assert t.timely((100, 100), (79, 105))
    assert not t.timely((100, 100), (79, 106))
    assert EncodingTarget(79, None).timely((100, 100), (79, 108))
    assert not EncodingTarget(78).timely((100, 100), (79, 100))
    assert not EncodingTarget(95).timely((100, 100), (80, 100))
    assert onset([110] * 16 + [135, 141, 150, 1]) == (18, 165.0, 1.25)


@pytest.fixture
def bt(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import brotli_trial

    return brotli_trial


class Backend:
    def __init__(self, winner=3):
        self.winner = winner
        self.observed = 0

    def activate(self, m):
        self.active = m

    def configure(self, spec, panel):
        self.active = 0
        self.sham = spec["sham"]

    def measure(self, seed, edge):
        self.observed += 1
        return (55 if self.sham or self.active in (self.winner, 7) else 130, 49), "ok"


def test_schedule_and_full_replay(bt):
    plan = bt.schedule()
    assert len(plan) == 420
    assert sum(p["sham"] for p in plan) == 60
    assert len(bt.orientations()) == 180 * 154
    for item in plan:
        configs = {bt.worker.binding(item, j) for j in range(8)}
        assert len(configs) == (1 if item["sham"] else 8)
    for sham in (True, False):
        server = Backend()
        spec = next(p for p in plan if p["sham"] == sham)
        doc = bt.perform(spec, server)
        assert server.observed == bt.cost(doc)
        assert server.active == 0
        assert doc["active"] == (0 if sham else 3)
        active, limit, trial, shadow, held, checks = bt.inspect(doc, spec)
        assert active != sham and limit == 82.5
        assert len(shadow) == 29 and len(checks) == 4 and len(held) == 20
        if not sham:
            assert trial.total == 75 and trial.held == 3
            bad = copy.deepcopy(doc)
            bad["decision"]["held"] = 7
            with pytest.raises(ValueError):
                bt.inspect(bad, spec)
        bad = copy.deepcopy(doc)
        bad["held"][0][0] = doc["shadow"][0][0]
        with pytest.raises(ValueError):
            bt.inspect(bad, spec)


def test_assignment_exact(bt):
    spec = {"old": ["1.0.3", 9, 12], "new": ["1.0.4", 3, 21]}
    assert bt.worker.binding(spec, 6) == bt.worker.Binding("1.0.3", 3, 12)
    assert bt.worker.binding(spec, 5) == bt.worker.Binding("1.0.3", 9, 21)
    assert bt.worker.binding(spec, 3) == bt.worker.Binding("1.0.4", 9, 12)


def test_source_for_probe_is_constant(bt):
    k = bt.worker
    files = {name: bytes([i]) * 44000 for i, name in enumerate(k.source.TRAIN)}
    for i in range(50):
        data = k.request(files, i)
        assert len(data) == 32768 and data == k.request(files, i)
    assert set(k.source.TRAIN).isdisjoint(set(k.source.EDGES))


def test_the_post_selection_check_can_miss_a_feasible_pair(bt):
    import brotli_review as r

    from kernsight.pilot import Block
    from kernsight.resources import EncodingTarget

    cases = []
    for i in range(55):
        values = {m: (130, 100) for m in range(8)}
        values[1] = (60, 114)
        values[3] = (65, 103)
        values[7] = (56, 103)
        cases.append(Block(i, tuple(range(8)), values, dict.fromkeys(range(8), True)))
    goal = EncodingTarget(100)
    shadow = cases[:29]
    held = cases[29:49]
    checks = cases[49:53]
    stats = r.assess(held, checks, goal)
    for name in r.POLICIES:
        act = r.shadow(shadow, goal, name).check(checks)
        assert act.held == {"post": 0, "time": 1, "code": 0, "full": 7}.get(name, 3)
        row = r.record(stats, act)
        assert row["size_lost"] == (name == "time")
        assert row["excess"] == (name == "full")
    checks[2] = Block(700, tuple(range(8)), values, {m: m != 3 for m in range(8)})
    act = r.shadow(shadow, goal, "nested").check(checks)
    assert act.confirmed == 3 and act.held == 0
    assert r.record(r.assess(held, checks, goal), act)["edge_veto"]


def test_historical_mask_algebra_and_all_predicates(bt):
    import brotli_table as h
    import numpy as np

    data = np.asarray(
        [
            [
                [100, 100, 0],
                [78, 106, 0],
                [80, 100, 0],
                [79, 105, 0],
                [80, 100, 0],
                [79, 110, 0],
                [80, 105, 0],
                [75, 104, 0],
            ]
        ],
        dtype=np.int64,
    )
    alarm, cv, fast, z, f, d = h.contrasts(data)[0]
    assert alarm == cv == 1
    assert (fast, z, f, d) == (170, 0, 136, 170)
    assert h.first(f) == 3 and h.first(fast) == 1
    s = h.summarize([((1, 1, fast, z, f, d), 1)])
    assert s["slow.5.alternative"] == 1 and s["slow.5.wider"] == 1
    for bits in range(0, 256, 2):
        m = h.first(bits)
        assert bool(m) == bool(bits & 126)
        if m:
            assert h.minimal(bits, m)
