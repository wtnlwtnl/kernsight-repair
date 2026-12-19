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
