"""A deterministic observation harness with one dip in the post-change votes."""

import json

import pytest

from kernsight import experiment as e
from kernsight import order_rule, pairing

LAYOUT = e.Layout(
    ("first", "second", "third"), (("a", ("first",)), ("b", ("second",)), ("c", ("third",)))
)
BASE = e.Measurement((100, 100, 100), True)
SLOW = e.Measurement((800, 160, 70), True)


def history(offset, *, error=False):
    yield from [BASE.durations_ns] * 16
    for i in range(offset + 11):
        x = SLOW if i >= offset and i != offset + 5 else BASE
        if error and i == offset:
            x = e.Measurement(SLOW.durations_ns, False)
        yield e.Pair(200 + i, 0, x, BASE)
    raise AssertionError("Consumed readings after the first alarm")


def measured(key, edits):
    return e.Measurement((100 if "a" in edits else 800, 100 if "b" in edits else 160, 70), True)


def trial(offset=8, *, guard=lambda _: {"ok": True}, measure=measured, error=False, **options):
    return e.run(
        LAYOUT,
        history(offset, error=error),
        measure,
        guard,
        seed=4099,
        detector="serial",
        **options,
    )


@pytest.mark.parametrize("offset", [0, 4, 5, 8, 13])
def test_time_and_arms(offset, monkeypatch):
    votes = []

    def draw(b):
        assert b == 1
        votes.append(len(votes) % 2)
        return votes[-1]

    monkeypatch.setattr(order_rule.secrets, "randbits", draw)
    item = trial(offset)
    assert votes == item["order_bits"] and len(votes) == 13
    assert item["alarm"]["position"] == 16 + offset + 11
    assert item["observed"] == 73 and item["status"] == "complete"
    assert item["reversal"]["conditions"] == 4
    assert item["pilot"]["votes"] == 11 + int(offset >= 5)
    assert item["scope"]["unobserved_orders"]
    assert e.recommend(item, ["second"], opposite=True) == ("a", "b")
    assert e.recommend(item, []) == ("a",)
    assert e.recommend(item, [], radius_bp=1) is None
    assert e.replay(json.loads(json.dumps(item))) == item and len(votes) == 13
    with pytest.raises(ValueError):
        pairing.receipt(item, [])


def test_unobserved_is_stronger():
    seen = set()

    def call(ticket, edits):
        seen.add(ticket)
        if len(seen) == 4 and len(edits) == 2:
            return SLOW
        return measured(ticket, edits)

    record = trial(measure=call)
    assert record["reversal"]["minimum_with_validity"] == 12
    assert not record["scope"]["unobserved_orders"]
    assert e.recommend(record, []) == ("a",)
    assert e.recommend(record, [], opposite=True) is None


def test_changed_records():
    for change in ("flip", "omit", "extra", "bad", "policy", "price"):
        item = trial()
        if change == "flip":
            item["order_bits"][2] ^= 1
        elif change == "omit":
            item["order_bits"].pop()
        elif change == "extra":
            item["order_bits"].append(1)
        elif change == "bad":
            item["order_bits"][0] = True
        elif change == "policy":
            item["pilot"]["exceptions"] = []
        else:
            item["pilot"]["votes"] = 11
        with pytest.raises(ValueError):
            e.replay(item)


def test_evidence_before_application():
    for k in ("ordered", "prune"):
        with pytest.raises(ValueError):
            trial(**{k: True})
    for item in (trial(guard=lambda edits: {"ok": edits != {"a"}}), trial(error=True)):
        assert item["status"] in ("behavior_rejected", "monitor_rejected")
        assert not e.recommend(item, ["second"])
        assert not e.recommend(item, [], opposite=True)


def test_singleton():
    def lone(key, edits):
        if "a" in edits:
            return BASE
        return SLOW

    item = trial(offset=13, measure=lone)
    assert item["reversal"]["opposite_votes"] == 24
    assert item["pilot"]["votes"] == 19
    assert item["pilot"]["requests"] == 26
    assert item["scope"]["unobserved_orders"]
    assert e.recommend(item, ["second"], opposite=True) == ("a",)


def test_expanded_receipt_and_old_record(monkeypatch):
    # The same scheduled interventions now answer an additional question.
    monkeypatch.setattr(order_rule.secrets, "randbits", lambda _: 1)
    old = trial()
    extended = e.run(
        LAYOUT, history(8), measured, lambda _: {"ok": True}, seed=4099, detector="serial-range"
    )
    assert old["requests"] == extended["requests"]
    assert old["level"] == 1 and e.recommend(old, [], radius_bp=1) is None
    assert extended["reversal"]["steps_and_votes"] == [[1, 12]]
    end = extended["scope"]["radius_bp"]
    assert end > 0 and extended["level"] == 1 + end
    assert e.recommend(extended, [], radius_bp=end) == ("a",)
    assert e.recommend(extended, ["second"], radius_bp=end) == ("a", "b")
    assert e.recommend(extended, [], opposite=True) == ("a",)
    with pytest.raises(ValueError):
        e.recommend(extended, [], radius_bp=1, opposite=True)
    extended["reversal"]["joint_scores_bp"][0] -= 1
    with pytest.raises(ValueError):
        e.replay(extended)


def test_expansion_with_behavior_veto():
    record = e.run(
        LAYOUT,
        history(8),
        measured,
        lambda edits: {"ok": edits != {"a"}},
        seed=5,
        detector="serial-range",
    )
    assert record["status"] == "behavior_rejected" and record["level"] == -1
    assert e.recommend(record, ["first"]) is None
    assert e.recommend(record, ["first"], radius_bp=5) is None
