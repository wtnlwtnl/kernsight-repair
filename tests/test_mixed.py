import json
from collections import Counter
from pathlib import Path

import pytest

from kernsight import mixed as m
from kernsight.jobs import Alarm, Observation, detect
from kernsight.subsets import Block, certify, request_second


def trials(n=10, offsets=(100, 20, 10), after=(20, 80, 10), start=0):
    elapsed = tuple(
        tuple(after[k] if k in m.bits(i) else offsets[k] for k in range(3)) for i in range(8)
    )
    return [
        m.Trial(seed, tuple(range(8)), elapsed, (True,) * 8) for seed in range(start, n + start)
    ]


def test_local_alarm_persistent_same_component_only_and_past_only():
    warm = [Observation((400, 20, 10), (1, 1, 1))] * 16
    one = Observation((20, 100, 10), (1, 1, 1))
    other = Observation((20, 20, 100), (1, 1, 1))
    hist = warm + [one, other, one, one]
    assert detect(hist) is None
    assert detect(hist[:-1], monitor_components=True) is None
    a = detect(hist, monitor_components=True)
    assert a.index == 19 and a.order["projection"][0] == 1
    assert a == detect(hist + [Observation((5, 10, 5000), (1, 1, 1))], monitor_components=True)
    loaded = Observation((20, 100, 10), (1, 5, 1))
    assert detect(warm + [loaded] * 5, monitor_components=True) is None


def test_overbroad_undo_harms_healthy_change_despite_total_win():
    alarm = Alarm(20, {"projection": (0, 1, 2)}, (50, 130, 30), 1.25)
    rows = trials(20, (400, 20, 10), (20, 80, 10))
    assert m.passes("phase", rows[:10], alarm, 3)
    assert not m.passes("necessary", rows[:10], alarm, 3)
    assert m.passes("adaptive", rows[:10], alarm, 1)
    result = m.untouched(rows, alarm.limits)
    assert result[3]["harm_slots"] == [1]
    assert result[3]["dominated"] and result[3]["faster_subsets"] == [1]
    assert result[3]["common"] and result[1]["common"]
    assert not result[1]["harm"] and not result[1]["dominated"]
    assert not result[0]["common"]
    with pytest.raises(ValueError, match="twenty"):
        m.untouched(rows[:-1], alarm.limits)


def test_mask_conversion_matches_frozen_protocol_and_uses_prespecified_arms_only():
    alarm = Alarm(17, {"projection": (2, 0, 1)}, (40, 40, 40), 1.25)
    blocks = trials(offsets=(100, 10, 200), after=(10, 10, 10))
    next_blocks = trials(offsets=(100, 10, 200), after=(10, 10, 10), start=20)
    local = [
        Block(x.seed, (0, 2, 1, 3), tuple(x.elapsed[k] for k in (0, 4, 1, 5)), (True,) * 4)
        for x in blocks
    ]
    for policy in ("adaptive", "necessary", "phase", "total"):
        for i, k in enumerate((4, 1, 5), 1):
            assert m.passes(policy, blocks, alarm, k) == certify(local, alarm, i).passes(policy)
        expected = request_second(policy, alarm, certify(local, alarm, 1), local)
        choice = m.select(policy, alarm, [], blocks, next_blocks)
        assert choice.first == 4
        assert (choice.second or None) == ({1: 4, 2: 1, 3: 5}.get(expected))
    assert m.select("adaptive", alarm, [], blocks, next_blocks) == (4, 5, 5)
    assert m.executions("adaptive", m.Selection(4, 5, 5)) == 100
    assert m.executions("top", m.Selection(4, 0, 4)) == 40
    assert m.select("total", alarm, [], blocks, None) == (4, 0, 4)
    with pytest.raises(ValueError, match="shortlist"):
        m.deletion_check(blocks, alarm, 2)
    with pytest.raises(ValueError):
        m.pair_check(blocks + [blocks[0]], alarm, 4)


def test_census_and_replay_verifies_arms(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import mixed_releases as experiment

    cases = list(experiment.schedule())
    assert len(cases) == 560 and len({x["seed"] for x in cases}) == 560
    assert Counter(x["kind"] for x in cases) == {
        "single": 168,
        "double": 168,
        "triple": 56,
        "volume": 56,
        "unmetered": 56,
        "forward": 56,
    }
    counts = Counter(tuple(sorted(x["keys"])) for x in cases)
    assert len(counts) == 56 and set(counts.values()) == {10}
    spec = next(s for s in cases if s["kind"] == "double")

    def simulated(arm, counts, inputs):
        return tuple(c * v() for c, v in zip(counts, arm, strict=True)), []

    functions = {k: {"base": lambda: 1000, "optimized": lambda: 100} for k in experiment.KEYS}
    monkeypatch.setattr(experiment, "prepare", lambda *args: None)
    monkeypatch.setattr(experiment, "execute", simulated)
    monkeypatch.setattr(experiment, "compare", lambda *args: True)
    record = json.loads(json.dumps(experiment.episode(spec, functions)))
    assert record["active"] == spec["expected"]
    results = list(experiment.evaluate(record, spec))
    assert len(results) == 2 * len(m.POLICIES)
    assert any(r["verified_exact"] for r in results if r["monitor"] == "combined")
    record["active"] = 0
    with pytest.raises(ValueError, match="Live"):
        list(experiment.evaluate(record, spec))
    record["trials"][-1][-1][0] = 0
    with pytest.raises(ValueError, match="order"):
        list(experiment.evaluate(record, spec))
