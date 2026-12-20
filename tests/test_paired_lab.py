"""Named, replayable coupled tests in the standard-library port."""

from __future__ import annotations

import json

import pytest

from kernsight import experiment as e
from kernsight import explain, pairing

LAYOUT = e.Layout(
    ("first", "second", "third"), (("a", ("first",)), ("b", ("second",)), ("c", ("third",)))
)
BASE = e.Measurement((100, 100, 100), True)
SLOW = e.Measurement((800, 160, 70), True)


def execute(ticket, edits):
    return e.Measurement(
        tuple(
            100 if site in edits else v
            for site, v in zip(("a", "b", "c"), SLOW.durations_ns, strict=True)
        ),
        True,
    )


def guard(_):
    return {"outputs": True}


def trace(m, steps):
    yield from [BASE.durations_ns] * 16
    for i in range(m + steps):
        shot = BASE if i < m else SLOW
        order = (BASE, shot) if i % 2 else (shot, BASE)
        yield e.Pair(81 + i, i % 2, *order)


@pytest.mark.parametrize("m", [4, 8, 9, 12])
@pytest.mark.parametrize("prune", [False, True])
def test_decision_stops_after_eight_and_replays(m, prune):
    def history():
        yield from trace(m, 8)
        raise AssertionError("looked at future observation")

    row = e.run(LAYOUT, history(), execute, guard, seed=20268, detector="paired", prune=prune)
    assert e.replay(json.loads(json.dumps(row))) == row
    assert row["alarm"]["position"] == 16 + m + 8 and row["status"] == "complete"
    assert row["monitoring"] == {"reference": 16, "old": m + 8, "live": m + 8}
    assert row["observed"] <= (73 if m <= 8 else 77)
    assert row["pilot"]["votes"] == (10 if m <= 8 else 11)
    assert row["pilot"]["requests"] == (13 if m <= 8 else 14)
    assert e.recommend(row, []) == ("a",)
    assert e.recommend(row, ["second"]) == ("a", "b")
    assert explain.receipt(row, ["second"])
    if not prune:
        assert pairing.receipt(row, ["second"])
    row["pairs"][-1][1] = 1 - row["pairs"][-1][1]
    with pytest.raises(ValueError):
        e.replay(row)


def test_silence_wrong_checks_and_repeated_tokens():
    def run(history):
        return e.run(LAYOUT, history, None, None, seed=5, detector="paired")

    prefix = list(trace(4, 7))
    no = run(prefix)
    assert e.replay(no)["status"] == "no_alarm"
    mismatch = e.Pair(1235, 0, SLOW, e.Measurement(BASE.durations_ns, False))
    bad = run([*prefix, mismatch])
    assert bad["status"] == "monitor_rejected"
    assert not bad["observed"] and not e.recommend(bad, [])
    for last in [
        prefix[-1],
        SLOW,
        e.Pair(596, True, BASE, SLOW),
        e.Pair(0, 1, BASE, BASE.durations_ns),
    ]:
        with pytest.raises(ValueError):
            run([*prefix, last])
    with pytest.raises(ValueError):
        run(trace(24, 1))
    with pytest.raises(ValueError):
        e.run(LAYOUT, prefix, None, None, seed=1, detector="paired", ordered=True)


def test_altered_inference_corruptions():
    data = e.run(LAYOUT, trace(10, 12), execute, guard, seed=4, detector="paired")
    for change in ("votes", "prefix", "old", "repeat", "uncoupled", "trigger"):
        altered = json.loads(json.dumps(data))
        if change == "votes":
            altered["pilot"]["votes"] = 10
        elif change == "prefix":
            altered["history_ns"][-1][1] += 1
        elif change == "old":
            altered["monitoring"]["old"] = 0
        elif change == "repeat":
            altered["pairs"].append(altered["pairs"][-1])
        elif change == "uncoupled":
            altered["detector"] = "two"
        else:
            altered["pairs"][-1][-1] = False
        with pytest.raises(ValueError):
            e.replay(altered)
