"""Two shared sites have 4 versions independent of the 32768 deadline masks."""

import importlib
from collections import Counter
from pathlib import Path

import pytest


@pytest.fixture
def suite(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("suite_trial")


def test_suite_schedule(suite):
    specs = suite.cases()
    assert len(specs) == 80 and suite.BINDING == (0, 1023, 31744, 32767)
    assert Counter((s["cell"], s["sham"]) for s in specs) == {
        (c, sham): (4 if sham else 16) for c in suite.CHANGES for sham in [True, False]
    }
    observed = set()
    for s in specs:
        rows = list(suite.schedule(s))
        assert 20 <= s["change"] <= 28
        assert Counter(phase for phase, *_ in rows) == {
            "warm": 3,
            "monitor": s["change"] + 12,
            "decision": 19,
            "held": 64,
            "check": 4,
        }
        for i, (phase, v, token, order, timed) in enumerate(rows):
            assert v == (s["release"] if s["sham"] or i >= 3 + s["change"] else "1.44.2")
            assert sorted(order) == ([0] if phase in ("warm", "monitor") else list(range(4)))
            if timed:
                assert token not in observed
                observed.add(token)


class Fake:
    def __init__(self, early):
        self.previous = early

    def block(self, keys, size, token, pins, timed):
        values = []
        ok = []
        for mask in pins:
            values.append(
                [
                    0 if not timed else 10 if self.previous or mask & (1 << j) else 30
                    for j in range(len(keys))
                ]
            )
            ok.append([True] * len(keys))
        return [token, pins, values, ok]


def example(suite):
    s = next(s for s in suite.cases() if s["cell"] == "primary" and not s["sham"])
    return s, suite.episode(s, {"1.44.2": Fake(True), "2.0.0": Fake(False)})


def test_suite_mapping(suite):
    s, doc = example(suite)
    chart, rows, held, checks, errors = suite.parse(doc, s)
    assert chart.first("combined", "contract", 1) == s["change"] + 1
    assert len(rows) == 19 and len(held) == 64 and errors == 0
    assert checks == dict.fromkeys(range(4), True)
    assert rows[0].elapsed[1] == (10,) * 10 + (30,) * 5
    assert rows[-1].elapsed[2] == (30,) * 10 + (10,) * 5
    row = doc["log"][-1][-1]
    row[3][row[1].index(1023)][3] = False
    _, _, _, checks, errors = suite.parse(doc, s)
    assert not checks[1] and checks[2] and errors == 1


@pytest.mark.parametrize("change", ["ticket", "order", "size", "control", "incomplete"])
def test_suite_damage(suite, change):
    s, doc = example(suite)
    record = doc["log"][-5][-1]
    if change == "ticket":
        record[0] += 1
    elif change == "order":
        record[1].reverse()
    elif change == "size":
        record[2][-1].pop()
    elif change == "control":
        record[3][record[1].index(0)][0] = False
    else:
        doc["log"].pop()
    with pytest.raises(ValueError):
        suite.parse(doc, s)


@pytest.fixture
def study(suite):
    return importlib.import_module("suite_study")


def test_constant_rule_any_deadlines(study, suite):
    s, doc = example(suite)
    row = study.examine(s, suite.parse(doc, s))
    assert row["regular"]["mask"] == 3
    assert row["regular"]["labels"] == []
    # G alone takes 250 against a total reference of 150. At 1.6667 it passes.
    assert row["marked"]["held_level"]["boundary"] == 1667
    assert row["possible"] and row["constant_possible"]


def test_many_deadlines(study, suite):
    s, doc = example(suite)
    # With G pinned, just the last two joins miss their individual deadlines.
    # J alone often leaves excessive job time.
    for phase, _, (_, order, times, _) in doc["log"]:
        if phase not in ("decision", "held"):
            continue
        times[order.index(1023)] = [10] * 13 + [28, 28]
    timer = {}
    record = study.examine(s, suite.parse(doc, s), timer)
    assert record["possible"] and not record["constant_possible"]
    assert record["regular"]["labels"] == [[8191, 1]]
    out = study.summarize([record])["regular"]
    assert out["methods"]["boundary"]["supported"] == 1
    assert out["methods"]["switch"]["gain"] == 1
    assert out["methods"]["sites"]["gain"] == 1
    assert out["methods"]["independent"]["gain"] == 0
    assert out["simpler"] == [8192] and out["one_switch"] == 0
    assert study.describe_times([dict(timer, index=s["index"])], [record])["proposals"] == 1


def test_missing_alarm(study, suite):
    s = next(s for s in suite.cases() if s["sham"])
    doc = suite.episode(s, {s["release"]: Fake(True)})
    row = study.examine(s, suite.parse(doc, s))
    assert row["regular"] == {} and not row["marked"]["mask"]
    assert not row["possible_anchor"] and row["alarm"] is None
    assert study.summarize([row])["regular"]["full"] == 0


def test_table_votes():
    import random

    import numpy as np

    from kernsight import assignment_table as ref
    from kernsight import pilot

    rng = random.Random(15)
    for d in (2, 5, 9):
        limits = tuple(1.5 * (14 + j) for j in range(d))
        rows = [
            pilot.Block(
                t,
                (0, 1, 2, 3),
                {m: tuple(rng.randrange(10, 40) if m else 35 for _ in range(d)) for m in range(4)},
                {0: True, 1: t % 4 != 1, 2: True, 3: True},
            )
            for t in range(15)
        ]
        for r in (0, 222, 2000):
            full = ref.full(rows, limits, range(4), dict.fromkeys(range(4), True), r)
            for m in (1, 2, 3):
                for j in range(1 << d):

                    def hit(row, rad, m=m, j=j, limits=limits):
                        return (
                            sum(row.elapsed[m]) * 10000 < (8000 - rad) * sum(row.elapsed[0])
                            and sum(row.elapsed[m]) * 15000 <= (15000 - rad) * sum(limits)
                            and all(
                                x * 15000 <= (15000 - rad) * limits[i]
                                for i, x in enumerate(row.elapsed[m])
                                if j >> i & 1
                            )
                        )

                    assert full.hits[m, j] == sum(b.valid[m] and hit(b, r) for b in rows)
                    assert full.misses[m, j] == sum(b.valid[m] and not hit(b, -r) for b in rows)
            assert not full.eligible(1)[1].any()
    with pytest.raises(ValueError):
        ref.above(np.zeros(3))
    with pytest.raises(ValueError):
        ref.full(rows + rows, limits, range(4), dict.fromkeys(range(4), True))


def test_joint_majority_can_fail_despite_both_individual_majorities():
    from kernsight import assignment_table as ref
    from kernsight import pilot

    # With only one edit, the protected deadline is met on two of three
    # requests per stage, but both deadlines hold together only once.
    rows = [
        pilot.Block(
            i,
            (0, 1, 2, 3),
            {0: (50, 50), 1: t, 2: (50, 50), 3: (10, 10)},
            dict.fromkeys(range(4), True),
        )
        for i, t in enumerate(((10, 10), (10, 17), (17, 10)))
    ]
    table = ref.full(rows, (15.0, 15.0), range(4), dict.fromkeys(range(4), True))
    assert table.hits[1].tolist() == [3, 2, 2, 1]
    assert table.eligible(2)[1].tolist() == [True, True, True, False]
    assert table.eligible(2)[3, -1]
    # One extra unaffected stage makes AB an intermediate target.
    third = [
        pilot.Block(r.token, r.order, {a: (*t, 10) for a, t in r.elapsed.items()}, r.valid)
        for r in rows
    ]
    full = ref.full(third, (15.0,) * 3, range(4), dict.fromkeys(range(4), True))
    plans = ref.assignments(full, (0, 1), (3, 4), 3, ((5, 1), (6, 1)))
    assert plans["independent"][3] == 1 and plans["boundary"][3] == 3
    assert not full.accepted(plans["independent"], 2).all()
    assert full.accepted(plans["boundary"], 2).all()
