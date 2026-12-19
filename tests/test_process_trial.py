import copy
import json
from pathlib import Path

import numpy as np
import pytest

from kernsight import attribution as at
from kernsight import pipelines as pl
from kernsight import replica as rp
from kernsight.transaction import transact


@pytest.mark.parametrize("layout", list(rp.LAYOUTS))
def test_process_exchange_returns_complete_semantic_values(layout):
    with rp.Cluster(layout) as cluster:
        cluster.bind(pl.FAMILIES, 0)
        cluster.prepare(317, "short", False)
        spans, old = cluster.call()
        cluster.bind(pl.FAMILIES, (1 << rp.SIZE) - 1)
        other, new = cluster.call()
        assert old == new
        assert all(len(e[2]) == len(q) for e, q in zip(spans, rp.LAYOUTS[layout], strict=True))
        features = at.features([spans, other])
        assert np.all(features["exclusive"] <= features["inclusive"])
        cluster.prepare(319, "short", True)
        _, changed = cluster.call()
        cluster.bind(pl.FAMILIES, 0)
        _, original = cluster.call()
        assert changed != original
    assert not cluster.processes


def test_wait_union_and_clock_do_not_use_latency_after_alarm():
    warm = [(100, 15, [(12, 60), (20, 90)]), (70, 50, []), (30, 20, [])]
    slow = [(250, 20, [(12, 65), (22, 240)]), (70, 50, []), (180, 170, [])]
    t = [warm] * 20 + [slow] * 2
    v = at.features(t)
    assert list(v["exclusive"][0]) == [22, 70, 30] and v["sum"][0, 0] == 0
    assert at.crossings([row[0][0] for row in t]) == 21
    contract, order, _ = at.shortlist(t)
    assert order["exclusive"][0] == 2 and order["inclusive"][0] == 0
    assert contract.timely((250, 70, 180), (100, 85, 20))
    with pytest.raises(ValueError):
        at.shortlist(t + [slow])
    with pytest.raises(ValueError):
        at.features([[(100, 15, [(12, 107)])]])


class Fake:
    def __init__(self, mode):
        self.mode = mode
        self.active = 0
        self.seen = []

    def activate(self, mask):
        self.active = mask

    def measure(self, seed, edge):
        if seed == 5 and self.mode == "error":
            raise RuntimeError("worker exception")
        timely = self.active == 5 and (seed < 3 or self.mode != "audit")
        self.seen.append((seed, self.active, edge))
        return (60 if timely else 140, 42, 43), str(
            edge and self.mode == "behavior" and self.active == 5
        )


@pytest.mark.parametrize(
    ("mode", "cost", "state", "reason"),
    [
        ("ok", 73, 5, "retained"),
        ("audit", 37, 0, "futile"),
        ("behavior", 73, 0, "behavior"),
        ("error", 0, 0, "exception"),
    ],
)
def test_rollback_on_any_failure(mode, cost, state, reason):
    server = Fake(mode)
    args = (server, 0, lambda k: k, at.RootTarget((100, 100, 100)), (0, 2, 1), tuple(range(17)))
    if mode == "error":
        with pytest.raises(RuntimeError, match="worker"):
            transact(*args)
    else:
        v = transact(*args)
        assert v.reason == reason and v.executions == cost
        assert v.guards + v.executions == len(server.seen)
        assert v.held == state
    assert server.active == state


def test_complete_layout_pairing_and_event_replay(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import process_trial as s

    samples = list(s.schedule())
    assert len(samples) == 320
    assert sum(a["before"] == a["after"] for a in samples) == 64
    layouts = {}
    for spec in samples:
        key = (spec["layout"], spec["before"], spec["regime"], spec["after"])
        layouts[key] = s.sequences(spec), spec["placement"]
    for (_, a, b, c), x in layouts.items():
        assert x == layouts["chain", a, b, c]
    spec = next(
        a for a in samples if a["layout"] == "tree" and a["before"] == 63 and a["after"] == 0
    )

    class Model:
        def bind(self, _, assignment):
            self.binding = assignment

        def prepare(self, seed, regime, edge):
            self.mode = edge

        def call(self):
            # A deep leaf is delayed. Its ancestors wait but their own work is unchanged.
            extra = 0 if self.binding & 32 else 300
            raw = [
                (220 + extra, 20, [(20, 100), (35, 220 + extra)]),
                (80, 30, [(10, 30), (15, 60)]),
                (180 + extra, 65, [(20, 135 + extra)]),
                (20, 18, []),
                (15, 10, []),
                (100 + extra, 80 + extra, []),
            ]
            return raw, (0,)

    log = s.Log(spec, cluster=Model())
    answer, expense = s.episode(log)
    offline = s.episode(s.Log(spec, events=json.loads(json.dumps(log.events))))
    assert offline == (answer, expense)
    scores = {x["method"]: x for x in answer}
    assert scores["exclusive"]["outcome"] == "minimal"
    assert scores["exclusive"]["held"] == 32
    assert expense["policy_calls"] <= 75 * expense["distinct_transactions"]
    bad = copy.deepcopy(log.events)
    bad[2][0][2] += 1
    with pytest.raises(ValueError, match="order"):
        s.episode(s.Log(spec, events=bad))


def test_rebuild_checks_group_totals_and_empty_action(tmp_path, monkeypatch):
    import gzip

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import process_trial as s

    class Model:
        def __init__(self, layout):
            self.layout = layout

        def bind(self, _, assignment):
            self.binding = assignment

        def prepare(self, seed, regime, edge):
            pass

        def call(self):
            delta = 0 if self.binding & 32 else 300
            records = []
            for i, ch in enumerate(rp.LAYOUTS[self.layout]):
                t = 220 - 20 * i + (delta if i == 5 or self.layout == "chain" or i in {0, 2} else 0)
                waits = [(9 + j, t - 8) for j in range(len(ch))]
                records.append((t, 10 + (delta if i == 5 else 0), waits))
            return records, [0]

    small = [a for a in s.schedule() if a["before"] in (60, 63)]
    monkeypatch.setattr(s, "schedule", lambda: iter(small))
    with gzip.open(tmp_path / "processes.jsonl.gz", "wt") as f:
        for spec in small:
            row = s.Log(spec, cluster=Model(spec["layout"]))
            s.episode(row)
            f.write(json.dumps({"spec": spec, "events": row.events}) + "\n")
    doc, table = s.rebuild(tmp_path)
    assert len(table) == len(small) * len(at.METHODS)
    for label, n in [("changes", 8), ("shams", 4)]:
        group = doc[label]
        assert group["all"]["scores"]["exclusive"]["n"] == n
        assert group["all"]["scores"]["exclusive"]["minimal"] == (8 if n == 8 else 0)
        assert sum(group[x]["scores"]["cpu"]["n"] for x in rp.LAYOUTS) == n
    assert doc["costs"]["assessment_calls"] == 8 * 2 * 21
