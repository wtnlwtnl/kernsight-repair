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


def preferred(radius=500, *, soft=2, bad=False, veto=False):
    tickets = {}

    def observe(key, edits):
        i = tickets.setdefault(key, len(tickets))
        # Three pilot requests. On some later rows AB meets the initial
        # deadlines, but its margin on the first stage is just one point.
        if i in range(3, 3 + soft) and edits == {"a", "b"}:
            return e.Measurement((149, 100, 70), not bad)
        return measured(key, edits)

    return e.run(
        LAYOUT,
        history(8),
        observe,
        lambda edits: {"ok": not veto or edits != {"a"}},
        seed=4099,
        detector="serial-priority" if radius is not None else "serial-range",
        priority_bp=radius,
    )


def test_preferred_point_and_grid_share_a_trial(monkeypatch):
    from kernsight import explain

    monkeypatch.setattr(order_rule.secrets, "randbits", lambda _: 0)
    new = preferred()
    old = preferred(None)
    assert old["requests"] == new["requests"]
    assert old["checks"] == new["checks"]
    assert old["scope"]["radius_bp"] == new["reversal"]["grid_radius_bp"] == 100
    assert new["priority_bp"] == new["pilot"]["priority_bp"] == 500
    assert new["reversal"]["priority_hits"] == new["reversal"]["priority_votes"] == 11
    assert new["scope"]["radius_bp"] == 500
    assert new["observed"] == old["observed"] == 73
    for r in (0, 1, 100, 101, 499, 500):
        assert e.recommend(new, [], radius_bp=r) == ("a",)
        assert e.recommend(new, ["second"], radius_bp=r) == ("a", "b")
    assert e.recommend(new, ["second"], radius_bp=501) is None
    assert e.recommend(new, [], opposite=True) == ("a",)
    assert explain.receipt(new, ["second"], radius_bp=500)["case"] == "two_edits"
    with pytest.raises(ValueError):
        e.recommend(new, [], radius_bp=1, opposite=True)
    for path, field in [
        (None, "priority_bp"),
        ("pilot", "priority_bp"),
        ("reversal", "priority_hits"),
        ("reversal", "priority_votes"),
        ("reversal", "grid_radius_bp"),
        ("scope", "radius_bp"),
    ]:
        mutated = json.loads(json.dumps(new))
        target = mutated[path] if path else mutated
        target[field] -= 1
        with pytest.raises(ValueError):
            e.replay(mutated)


def test_priority_never_removes_a_grid_answer_or_overrides_a_veto():
    assert preferred(1)["scope"]["radius_bp"] == 100
    assert preferred(2000)["scope"]["radius_bp"] == 100
    assert preferred(500, soft=3)["scope"]["radius_bp"] == 100
    for item in (preferred(bad=True), preferred(veto=True)):
        assert item["priority_bp"] == 500
        assert item["scope"] is None
        assert e.recommend(item, [], radius_bp=500) is None
    assert preferred(soft=0)["scope"]["radius_bp"] == 999


@pytest.mark.parametrize("bp", [True, 0, -1, 2001, 1.0, "200", None])
def test_preference_validated_before_first_request(bp):
    def never():
        raise AssertionError("The monitor must not start")
        yield

    with pytest.raises(ValueError, match="radius"):
        e.run(LAYOUT, never(), None, None, seed=3, detector="serial-priority", priority_bp=bp)
    if bp is not None:
        with pytest.raises(ValueError, match="requires"):
            e.run(LAYOUT, never(), None, None, seed=3, detector="serial-range", priority_bp=bp)


def test_no_alarm_keeps_the_original_preference():
    item = e.run(
        LAYOUT,
        [BASE.durations_ns] * 16,
        None,
        None,
        seed=3,
        detector="serial-priority",
        priority_bp=89,
    )
    assert item["status"] == "no_alarm" and item["priority_bp"] == 89
    assert e.recommend(item, [], radius_bp=89) is None
    assert e.replay(item) == item


def test_command_cannot_rechoose_after_confirmation(tmp_path, capsys):
    from kernsight import local_lab

    path = tmp_path / "frozen.json"
    path.write_text(json.dumps(preferred()))
    local_lab.main(["receipt", str(path), "--protect", "second", "--radius-bp", "500", "--explain"])
    reply = json.loads(capsys.readouterr().out)
    assert reply["priority_bp"] == reply["radius_bp"] == 500
    assert reply["suggested_edits"] == ["a", "b"] and not reply["executed"]
    with pytest.raises(SystemExit):
        local_lab.main(["receipt", str(path), "--priority-bp", "510"])


@pytest.mark.parametrize("mode", e.REVERSALS)
def test_extra_sensor_price_comes_from_actual_stop(mode):
    def calls():
        yield from [BASE.durations_ns] * 16
        for i in range(16):
            # Seven initial positives, six idles, then the eighth.
            value = SLOW if i < 7 or i == 13 else BASE
            yield e.Pair(i, 1, BASE, value)
        raise AssertionError("Used a call after calendar release")

    expected = {
        "informative_crossing": 14,
        "binary_precedence": False,
        "released_at": 16,
        "ranking_inputs": [7, 14],
    }
    data = e.run(
        LAYOUT,
        calls(),
        measured,
        lambda _: {"ok": True},
        seed=966,
        detector=mode,
        skip_idle=True,
        priority_bp=500 if mode == "serial-priority" else None,
    )
    assert data["skip_idle"] and data["alarm"]["signed"] == expected
    assert data["alarm"]["position"] == 32 and data["alarm"]["ranked"][:2] == ["a", "b"]
    assert data["alarm"]["projection"]["first"] > 0
    assert data["alarm"]["trigger_ns"] == list(BASE.durations_ns)
    assert data["pilot"]["votes"] == 12 and data["level"] > 0
    assert e.replay(json.loads(json.dumps(data))) == data
    data["alarm"]["signed"]["ranking_inputs"][1] = 16
    with pytest.raises(ValueError):
        e.replay(data)


def test_idle_flag_and_precedence():
    for flag in (1, None, "yes"):
        with pytest.raises(ValueError):
            trial(skip_idle=flag)
    for mode in ("two", "paired"):
        with pytest.raises(ValueError):
            e.run(
                LAYOUT,
                history(0),
                measured,
                lambda _: {"ok": True},
                seed=4099,
                detector=mode,
                skip_idle=True,
            )
    item = trial(5, skip_idle=True, error=True)
    assert item["status"] == "monitor_rejected" and e.replay(item) == item
    unchanged = trial(5, skip_idle=True)
    assert unchanged["alarm"]["signed"] == {
        "informative_crossing": 14,
        "binary_precedence": True,
        "released_at": 16,
        "ranking_inputs": [15, 16],
    }
    assert unchanged["alarm"]["ranked"] == trial(5)["alarm"]["ranked"]
    truncated = e.run(
        LAYOUT,
        history_without_extra(),
        measured,
        lambda _: {"ok": True},
        detector="serial",
        skip_idle=True,
        seed=889,
    )
    assert truncated["status"] == "no_alarm" and e.replay(truncated) == truncated


def history_without_extra():
    yield from [BASE.durations_ns] * 16
    for i in range(14):
        yield e.Pair(i, 0, SLOW if i < 7 or i == 13 else BASE, BASE)


@pytest.mark.parametrize("mode", e.REVERSALS)
def test_release_uses_actual_positions_and_scheduled_cutoffs(mode):
    def calls():
        yield from history_without_extra()
        raise AssertionError("Waiting would change the sample")

    data = e.run(
        LAYOUT,
        calls(),
        measured,
        lambda _: {"ok": True},
        seed=966,
        detector=mode,
        immediate_release=True,
        priority_bp=500 if mode == "serial-priority" else None,
    )
    info = data["alarm"]["signed"]
    assert info == {
        "informative_crossing": 14,
        "released_at": 14,
        "binary_distance": 7,
        "confirmation_schedule": 16,
        "binary_precedence": False,
        "ranking_inputs": [7, 14],
    }
    assert data["monitoring"] == {"reference": 16, "live": 14, "old": 14}
    assert data["alarm"]["position"] == 30
    assert data["pilot"]["votes"] == 12 and data["reversal"]["average_votes"] == 12
    assert e.replay(data) == data
    info["confirmation_schedule"] = 14
    with pytest.raises(ValueError):
        e.replay(data)


def test_immediate_precommit():
    for flag in (1, None, "yes"):
        with pytest.raises(ValueError):
            trial(immediate_release=flag)
    with pytest.raises(ValueError):
        trial(skip_idle=True, immediate_release=True)
    with pytest.raises(ValueError):
        e.run(
            LAYOUT,
            history(0),
            measured,
            lambda _: {"ok": True},
            seed=4099,
            detector="paired",
            immediate_release=True,
        )
    data = trial(5, immediate_release=True, error=True)
    assert data["status"] == "monitor_rejected" and e.replay(data) == data
