"""Compare every explanation to direct enumeration, independent of the state recurrence."""

import itertools
import json
from collections import Counter
from pathlib import Path

import pytest

from kernsight import cli, experiment, explain
from kernsight.deadlines import Report, Rule

HERE = Path(__file__).resolve().parents[1]
LAB = HERE / "examples/lab/receipt.json"


def small_rules():
    yield Rule(3, 1)
    for size in range(4):
        for maximal in itertools.combinations(range(7), size):
            if any(x & y in (x, y) for x, y in itertools.combinations(maximal, 2)):
                continue
            for edits in itertools.product((1, 4), repeat=size):
                yield Rule(3, 5, tuple(zip(maximal, edits, strict=True)))


def direct(f):
    choices = {j: f.lookup(j) for j in range(f.all + 1)}
    tally = Counter(choices.values())
    influence = []
    for i in range(f.width):
        swaps = larger = 0
        bit = 1 << i
        for j, a in choices.items():
            b = choices[j | bit]
            swaps += int(a != b)
            larger += int(a.bit_count() < b.bit_count())
        influence.append((swaps, larger))
    return choices, tally, tuple(influence)


def name(mask):
    return [s for i, s in enumerate("ABC") if mask & (1 << i)]


def step(f, selected, level=1, radius=0):
    return explain.explain(
        Report(f, level, 76), selected, stages="ABC", edits="ABC", radius_bp=radius
    )


def test_every_three_stage_rule_and_each_assignment():
    for f in small_rules():
        cases, tally, counts = direct(f)
        assert explain.counts(f) == (tally, counts)
        for j, a in cases.items():
            answer = step(f, j)
            if f.default.bit_count() == 1:
                assert answer["case"] == "one_edit_always"
                continue
            if a == f.default:
                forced = [m for m, x in cases.items() if m & j == m and x == a]
                n = min(m.bit_count() for m in forced)
                smallest = [m for m in forced if m.bit_count() == n]
                assert answer["smallest_forcing_set"] == name(min(smallest))
                assert answer["equally_small_sets"] == len(smallest)
                drops = {m for m in cases if m & j == m and cases[m ^ j].bit_count() == 1}
                minima = {m for m in drops if not any(t != m and t & m == t for t in drops)}
                assert set(explain.waivers(f, j)) == {(m, cases[m ^ j]) for m in minima}
            else:
                assert not explain.waivers(f, j)
                adding = [m ^ j for m, x in cases.items() if m & j == j and x == f.default]
                n = min(m.bit_count() for m in adding)
                best = [m for m in adding if m.bit_count() == n]
                assert answer["smallest_addition_for_pair"] == name(min(best))
                assert answer["equally_small_additions"] == len(best)


def test_one_rule_many_stages():
    d = 512
    # Six disjoint classes of 80 relevant stages and 32 irrelevant ones.
    masks = tuple(
        (((1 << d) - 1) ^ (((1 << 80) - 1) << (80 * i)), 1 if i < 3 else 2) for i in range(6)
    )
    f = Rule(d, 3, masks)
    report = Report(f, 501, 73)
    names = [str(j) for j in range(d)]
    answer = explain.explain(report, f.all, stages=names, edits="ab", radius_bp=500)
    assert answer["smallest_forcing_set"] == [str(j * 80) for j in range(6)]
    assert answer["equally_small_sets"] == 80**6
    assert all(len(row["drop"]) == 80 for row in answer["minimal_waivers"])
    assert len(answer["minimal_waivers"]) == 6
    by_edit, edges = explain.counts(f)
    assert sum(by_edit.values()) == 2**512
    assert by_edit[3] == (2**80 - 1) ** 6 * 2**32
    assert edges[0][1] == (2**80 - 1) ** 5 * 2**32 and not any(edges[-1])
    assert explain.explain(report, 0, stages=names, edits="ab", radius_bp=501) is None


def test_no_extrapolation_or_leaking_candidates():
    f = Rule(3, 5, ((3, 1),))
    assert step(f, 7, 0) is None and step(f, 7, -1) is None
    assert step(f, 3, 1, 1) is None
    for level in (-1, 0, 1):
        with pytest.raises(ValueError):
            step(f, 8, level)
        with pytest.raises(ValueError):
            step(f, 0, level, -1)
    with pytest.raises(ValueError):
        explain.explain(Report(f, 1, 76), 7, stages="AAB", edits="ABC")
    with pytest.raises(ValueError):
        explain.explain(Report(f, 1, 76), 7, stages="ABC", edits="AB")


def test_named_example(capsys):
    data = json.loads(LAB.read_text())
    ans = explain.receipt(data, data["stages"])
    assert ans["equally_small_sets"] == 2
    assert ans["minimal_waivers"] == [
        {"drop": ["refunds", "returns"], "remaining_edits": ["order_index"]}
    ]
    assert explain.receipt(data, [])["smallest_addition_for_pair"] == ["refunds"]
    cli.main(["receipt", str(LAB), "--explain"])
    assert json.loads(capsys.readouterr().out)["explanation"] == ans
    data["pilot"]["exceptions"][0]["covers"].append("returns")
    with pytest.raises(ValueError):
        explain.receipt(data, [])


def test_review_command(capsys):
    d = HERE / "examples/deadlines"
    args = [
        "deadlines",
        "--history",
        str(d / "history.csv"),
        "--blocks",
        str(d / "blocks.csv"),
        "--checks",
        str(d / "checks.csv"),
        "--explain",
        "--protect",
        "ABC",
    ]
    cli.main(args)
    obj = json.loads(capsys.readouterr().out)
    assert obj["explanation"]["smallest_forcing_set"] == ["C"]
    cli.main([*args, "--radius-bp", "927"])
    assert json.loads(capsys.readouterr().out)["explanation"] is None


def test_rejected_secondary_branch():
    layout = experiment.Layout(("first", "second"), (("a", ("first",)), ("b", ("second",))))
    record = experiment.run(
        layout,
        [(20, 20)] * 16 + [(200, 35)] * 2,
        lambda _, e: experiment.Measurement(
            (10 if "a" in e else 200, 10 if "b" in e else 35), True
        ),
        lambda e: {"edge": e != {"a"}},
        seed=14,
    )
    assert record["status"] == "anchor_only"
    assert explain.receipt(record, layout.stages) is None


def test_four_deadlines_can_be_jointly_necessary_on_a_three_input_pilot():
    from kernsight import deadlines, minimal, pilot

    def single(j):
        return tuple(200 if i == j else 40 for i in range(6))

    ids = (0, 1, 2, 3)
    runs = [
        pilot.Block(
            j,
            ids,
            {0: (200,) * 6, 1: single(j), 2: single(3 + j), 3: (40,) * 6},
            dict.fromkeys(ids, True),
        )
        for j in range(3)
    ]
    plan = deadlines.plan(runs, minimal.Target((150,) * 6, (0, 1)), (0, 1))
    assert len(plan.rule.cases) == 6
    # Each new singleton request misses exactly one stage. Cycle through the
    # stages again so every one-stage subset passes and any two from one
    # triple lose the majority. Check only the pilot combinatorics here.
    assert all(plan.rule.lookup(j) != 3 for j in range(64) if j.bit_count() < 4)
    witness = explain._minimum(explain.blockers(plan.rule), 63, 63)
    assert witness == explain.Minimum(27, 4, 9)
    assert len(explain.waivers(plan.rule, 63)) == 6
