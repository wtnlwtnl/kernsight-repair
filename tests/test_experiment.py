"""The paper decision on named, independently executable edits."""

import json
from contextlib import ExitStack

import pytest

from kernsight import cli, index_demo, jobs, monitor
from kernsight import experiment as e

LAYOUT = e.Layout(
    ("read", "sort", "filter", "merge"), (("a", ("read", "sort")), ("b", ("filter",)))
)
TRACE = [(20, 20, 20, 20)] * 16 + [(180, 10, 56, 10)] * 2


def measure(token, edits):
    return e.Measurement((10 if "a" in edits else 180, 10, 10 if "b" in edits else 56, 10), True)


def valid(_):
    return {"empty": True, "repeated": True}


def sample(*, prune=True, checks=valid, history=TRACE, call=measure, available=None):
    return e.run(LAYOUT, history, call, checks, seed=8504, prune=prune, available=available)


def test_stop_at_first_alarm():
    def observations():
        yield from TRACE
        raise AssertionError("Do not read the future")

    item = sample(history=observations())
    assert item["alarm"]["position"] == 18
    assert item["alarm"]["ranked"] == ["a", "b"]
    assert e.recommend(item, ["filter"]) == ("a", "b")
    assert e.recommend(item, ["read", "sort", "merge"]) == ("a",)
    assert e.recommend(item, []) == ("a",)
    assert e.recommend(item, [], radius_bp=2000) == ("a",)
    assert e.replay(json.loads(json.dumps(item))) == item
    assert item["status"] == "complete"
    assert item["observed"] == 72
    assert sample(prune=False)["observed"] == 76


@pytest.mark.parametrize("limit", [0, 15, 16, 17])
def test_short_history_never_executes(limit):
    def broken(*_):
        raise AssertionError("No arm can run")

    item = sample(history=TRACE[:limit], call=broken, checks=broken, available=broken)
    assert item["status"] == "no_alarm"
    assert e.recommend(item, []) is None


def test_no_eligible_snapshot():
    item = sample(available=lambda: False)
    assert item["status"] == "no_editable_snapshot" and item["observed"] == 0
    assert e.replay(item) == item


def test_behavior_veto_does_not_retry():
    other = sample(checks=lambda edits: {"a": edits != {"a"}})
    assert other["status"] == "anchor_only"
    assert e.recommend(other, LAYOUT.stages) == ("a", "b")
    assert e.recommend(other, []) is None
    assert e.recommend(other, LAYOUT.stages, radius_bp=1) is None
    main = sample(checks=lambda edits: {"a": len(edits) < 2})
    assert main["status"] == "behavior_rejected"
    assert e.recommend(main, LAYOUT.stages) is None
    with pytest.raises(ValueError):
        sample(checks=lambda _: {})
    with pytest.raises(ValueError):
        sample(checks=lambda edits: {"a": True} if edits else {"b": True})


def test_missing_witness_and_failed_action():
    def failed(token, edits):
        return e.Measurement(measure(token, edits).durations_ns, edits != {"b"})

    assert sample(call=failed)["status"] == "no_nominee"

    def control_failure(token, edits):
        return e.Measurement((1, 2, 3, 4), False)

    with pytest.raises(ValueError):
        sample(call=control_failure)


def test_bad_data():
    for stages, sites in [
        (("a", "b"), (("a", ("a",)), ("b", ("a",)))),
        (("a", "a"), LAYOUT.sites),
        (("a", "b"), (("a", ("a",)), ("a", ("b",)))),
    ]:
        with pytest.raises(ValueError):
            e.Layout(stages, sites)
    with pytest.raises(ValueError):
        sample(history=[(1, 2, 0, 3)])
    with pytest.raises(ValueError):
        sample(history=[(True, 2, 3, 4)])
    with pytest.raises(ValueError):
        e.recommend(sample(), ["filter", "filter"])
    with pytest.raises(ValueError):
        e.recommend(sample(), ["unknown"])
    with pytest.raises(ValueError):
        e.recommend(sample(), [], radius_bp=-1)


@pytest.mark.parametrize("which", ["rank", "time", "answer", "extra", "absent", "order", "check"])
def test_corrupted_receipt(which):
    x = sample()
    if which == "rank":
        x["alarm"]["order"].reverse()
    if which == "time":
        x["requests"][1][0] += 1
    if which == "answer":
        x["level"] = 8
    if which == "extra":
        x["requests"].append(x["requests"][0])
    if which == "absent":
        x["requests"].pop()
    if which == "order":
        x["requests"][0][1].reverse()
    if which == "check":
        x["checks"].pop()
    with pytest.raises(ValueError):
        e.replay(x)


def test_five_hundred_optional_goals():
    names = tuple(f"q{i}" for i in range(500))
    layout = e.Layout(names, (("left", names[:250]), ("right", names[250:])))

    def run(token, actions):
        return e.Measurement(
            ((10 if "left" in actions else 250),) * 250
            + ((10 if "right" in actions else 34),) * 250,
            True,
        )

    history = [(20,) * 500] * 17 + [run(1, set()).durations_ns] * 2
    x = e.run(layout, history, run, valid, seed=1, prune=True)
    assert x["status"] == "complete"
    assert len(x["pilot"]["exceptions"]) == 1
    assert e.recommend(x, ["q249"]) == ("left",)
    assert e.recommend(x, ["q250"]) == ("left", "right")


def test_online_matches_research_stream():
    import random

    rng = random.Random(181711)
    for d in (2, 3, 8):
        names = tuple(f"q{i}" for i in range(d))
        layout = e.Layout(names, tuple((name, (name,)) for name in names))
        for _ in range(15):
            ns = [tuple(rng.randint(155, 280) for _ in names) for _ in range(23)] + [(706,) * d] * 3
            chart = monitor.Stream.from_records([jobs.Observation(q, (1,) * d) for q in ns])
            t = chart.first("combined", "contract", 1)
            item = e.run(layout, ns, None, None, seed=0, available=lambda: False)
            assert item["alarm"]["position"] == t + 1
            assert item["alarm"]["order"] == list(chart.rank(t)[:3])


def test_real_queries():
    with ExitStack() as stack:
        store = index_demo.Shop(stack)
        for binding in store.copies:
            assert all(store.checks(binding).values())
            assert store.execute(2718, binding).correct


def test_cli(tmp_path, capsys):
    path = tmp_path / "saved.json"
    path.write_text(json.dumps(sample()))
    cli.main(["receipt", str(path), "--protect", "sort"])
    decision = json.loads(capsys.readouterr().out)
    assert decision["suggested_edits"] == ["a"] and not decision["executed"]
    cli.main(["receipt", str(path), "--protect", "filter"])
    assert json.loads(capsys.readouterr().out)["suggested_edits"] == ["a", "b"]
    with pytest.raises(SystemExit):
        cli.main(["lab", "--save", str(path)])


def test_example_receipt():
    from itertools import combinations
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "examples/lab/receipt.json"
    receipt = json.loads(path.read_text())
    assert receipt["observed"] == 72 and receipt["alarm"]["position"] == 26
    for count in range(5):
        for goals in combinations(receipt["stages"], count):
            answer = (
                ("order_index", "return_index")
                if set(goals) & {"refunds", "returns"}
                else ("order_index",)
            )
            assert e.recommend(receipt, goals) == answer


def test_reassignment_named_veto_and_sparse_receipts():
    from kernsight import pairing

    full = sample(prune=False)
    diagnosis = pairing.receipt(full, ["filter"], explain=True)
    assert diagnosis["status"] == "complete" and diagnosis["suggested_edits"] == ["a", "b"]
    assert diagnosis["explanation"]["smallest_forcing_set"] == ["filter"]
    assert diagnosis["pairing"]["counterexample"] is None
    failed = sample(prune=False, checks=lambda names: {"bad": names != {"a"}})
    anchor = pairing.receipt(failed, [])
    assert not anchor["suggested_edits"] and anchor["status"] == "anchor_only"
    veto = sample(prune=False, checks=lambda names: {"bad": len(names) < 2})
    assert pairing.receipt(veto, LAYOUT.stages)["status"] == "abstain"
    with pytest.raises(ValueError, match="unpruned"):
        pairing.receipt(sample(), [])
    full["requests"][-1][1].reverse()
    with pytest.raises(ValueError):
        pairing.receipt(full, [])


def test_reassignment_can_withdraw_a_named_recommendation(tmp_path, capsys):
    from kernsight import pairing

    tokens = {}

    def paired(ticket, edits):
        i = tokens.setdefault(ticket, len(tokens))
        short = i % 2 == 0
        value = (5 if short else 15) if "a" in edits else (8 if short else 64)
        return e.Measurement((value,) * 4, True)

    full = sample(prune=False, call=paired)
    assert e.recommend(full, []) == ("a",)
    assert len(full["requests"]) == 19
    path = tmp_path / "sample.json"
    path.write_text(json.dumps(full))
    cli.main(["receipt", str(path), "--pairing", "--protect", "none", "--explain"])
    lost = json.loads(capsys.readouterr().out)
    assert lost["suggested_edits"] == [] and lost["explanation"] is None
    info = lost["pairing"]
    assert info["observed_edits"] == ["a"] and info["guaranteed_level"] == -1
    fail = info["counterexample"]
    assert fail["needs"] == "hit" and fail["worst_votes"] == 8 and fail["required"] == 12
    assert sorted(fail["confirmation_row_to_control_zero_based"]) == list(range(16))
    preserved = pairing.receipt(full, [], groups=["short", "long"] * 8)
    assert preserved["suggested_edits"] == ["a"]
    assert preserved["pairing"]["counterexample"] is None


def test_ordered_fallback_and_replay(tmp_path, capsys):
    from kernsight import explain, pairing, questions

    def unresolved(_ticket, edits):
        return e.Measurement((10 if "a" in edits else 180, 10, 56, 10), True)

    output = e.run(LAYOUT, TRACE, unresolved, valid, seed=78, ordered=True)
    assert output["status"] == "partial" and output["sequence"]["job_only_fallback"]
    assert output["level"] == -1 and len(output["sequence"]["covered"]) == 8
    assert e.recommend(output, ["read", "sort", "merge"]) == ("a",)
    assert e.recommend(output, ["filter"]) is None
    assert e.recommend(output, [], radius_bp=1) is None
    assert explain.receipt(output, []) is None
    assert questions.review(output)["status"] == "outside_complete_report"
    with pytest.raises(ValueError, match="not defined"):
        pairing.receipt(output, [])
    saved = tmp_path / "order.json"
    saved.write_text(json.dumps(output))
    cli.main(["receipt", str(saved), "--protect", "read"])
    verdict = json.loads(capsys.readouterr().out)
    assert verdict["suggested_edits"] == ["a"] and not verdict["executed"]
    assert verdict["job_only_fallback"] and len(verdict["covered_stage_sets"]) == 8
    output["sequence"]["covered"].append(["filter"])
    with pytest.raises(ValueError):
        e.replay(output)


def test_ordered_checks_are_monotone():
    good = e.run(LAYOUT, TRACE, measure, valid, seed=451, ordered=True)
    assert good["status"] == "complete"
    assert e.recommend(good, []) == ("a",)
    assert e.recommend(good, ["filter"]) == ("a", "b")
    assert len(good["sequence"]["covered"]) == 16

    def veto(edits):
        return {"witness": edits != {"a"}}

    partial = e.run(LAYOUT, TRACE, measure, veto, seed=451, ordered=True)
    assert partial["status"] == "partial"
    assert e.recommend(partial, []) is None
    assert e.recommend(partial, LAYOUT.stages) == ("a", "b")
    blocked = e.run(LAYOUT, TRACE, measure, lambda edits: {"x": not edits}, seed=451, ordered=True)
    assert blocked["status"] == "behavior_rejected"
    assert not blocked["sequence"]["covered"] and e.recommend(blocked, []) is None
    with pytest.raises(ValueError, match="no pruning"):
        e.run(LAYOUT, TRACE, measure, valid, seed=4, ordered=True, prune=True)
    assert e.recommend(e.run(LAYOUT, [], measure, valid, seed=2, ordered=True), []) is None


def test_archived_ordered_example():
    from pathlib import Path

    data = json.loads((Path(__file__).parents[1] / "examples/lab/ordered.json").read_text())
    assert data["schema"] == e.ORDERED_VERSION
    assert e.recommend(data, []) == ("order_index",)
    assert e.recommend(data, ["returns"]) == ("order_index", "return_index")
    assert len(data["sequence"]["covered"]) == 16


@pytest.mark.parametrize(("detector", "n"), [("two", 2), ("three", 3), ("rank", 3)])
def test_selected_detector_keeps_the_same_decision_and_stops(detector, n):
    def history():
        yield from TRACE
        if n == 3:
            yield TRACE[-1]
        raise AssertionError("examined post-alarm history")

    v = e.run(LAYOUT, history(), measure, valid, seed=0, prune=True, detector=detector)
    assert v["alarm"]["position"] == 16 + n
    assert v["status"] == "complete"
    assert ("detector" in v) == (detector != "two")
    assert e.replay(v) == v
    v["detector"] = "two" if n == 3 else "three"
    with pytest.raises(ValueError):
        e.replay(v)


def test_rank_limited_to_fixed_horizon_and_can_ignore_three_high():
    trace = [TRACE[-1]] + TRACE[:15] + [TRACE[-1]] * 3
    assert e._onset(LAYOUT, trace, detector="rank")[1] is None
    assert e._onset(LAYOUT, trace, detector="three")[1]["position"] == 19
    with pytest.raises(ValueError):
        e._onset(LAYOUT, TRACE, detector="unknown")
    with pytest.raises(ValueError):
        e._onset(LAYOUT, [TRACE[0]] * 41, detector="rank")
    one = e.run(LAYOUT, [TRACE[0]] * 40, measure, valid, seed=72, detector="rank")
    assert e.replay(one)["status"] == "no_alarm"
