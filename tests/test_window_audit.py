import importlib
import random
from itertools import combinations
from math import comb
from pathlib import Path

import pytest

from kernsight import minimal, pilot
from kernsight import window_audit as w


def direct(table, sample, k):
    if any(table.veto[i] for i in sample) or k > len(sample):
        return -1
    return min(
        sorted((table.scores[i][j] for i in sample), reverse=True)[k - 1]
        for j in range(len(table.scores[0]))
    )


def test_counts_and_error_event_against_every_subset():
    gen = random.Random(51992)
    for i in range(65):
        size = gen.randint(4, 12)
        n = gen.randint(1, size)
        cols = gen.choice((1, 3))
        scores = []
        veto = []
        for _ in range(size):
            bad = gen.random() < 0.06
            veto.append(bad)
            row = [gen.choice((-1, 0, 1, 501, 981, 2001)) for _ in range(cols)]
            scores.append((-1, *row[1:]) if bad else tuple(row))
        table = w.Window(tuple(scores), tuple(veto))
        truth = min(sorted(x[j] for x in scores)[(size - 1) // 2] for j in range(cols))
        assert table.truth == truth
        for k in {gen.randint(1, n + 1), w.threshold(size, n)}:
            outcomes = [direct(table, s, k) for s in combinations(range(size), n)]
            denom = comb(size, n)
            assert len(outcomes) == denom
            for level in (0, 1, 501, 2001, truth + 1):
                assert table.count(n, k, level) == sum(x >= level for x in outcomes)
            if k == w.threshold(size, n):
                over = sum(x > truth for x in outcomes)
                assert over * 20 <= denom
                assert w.evaluate(table, n)["finite"]["error"] == over


def test_tie_and_timing_order_change():
    first = w.Window(((2001, 1, 1),) * 20, (False,) * 20)
    second = w.Window(((2001, -1, 1),) * 20, (False,) * 20)
    for forward in (True, False):
        table = first + second if forward else second + first
        evidence = w.evaluate(table, 13)
        assert table.truth == -1
        assert evidence["error"] == forward
        assert evidence["finite"]["error"] == sum(
            comb(20, i) * comb(20, 13 - i) for i in range(10, 14)
        )
        assert w.evaluate(table, 13, allow=False)["finite"]["anchor"] == 0
    assert w.threshold(47, 26) == 17
    assert w.threshold(94, 26) == 18
    assert w.threshold(13, 13) == 7


def test_schedule_no_replacement_and_invalid_rows():
    a = w.plan(40, 14, random.Random(11))
    assert list(a) == sorted(set(a)) and min(a) >= 1 and max(a) <= 40
    assert len(a) == 14
    with pytest.raises(ValueError):
        w.Window(((0, 1),), (True,))
    with pytest.raises(ValueError):
        w.plan(10, 11)


def test_mapping_positions_to_the_same_physical_edits(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    ws = importlib.import_module("window_study")
    target = minimal.Target((50, 50, 50), (0, 1), local=True)
    items = []
    for j, (keys, mask) in enumerate([(("x", "y", "z"), 6), (("z", "y", "x"), 3)]):
        slots = tuple(range(7))
        out = {m: (40, 40, 40) if m == mask else (100, 100, 100) for m in slots}
        rows = [pilot.Block(i + 100 * j, slots, out, dict.fromkeys(slots, True)) for i in range(50)]
        item = ws.assemble(
            j, str(j), keys, target, (0, 1, 2), True, rows[:3], rows[3:], dict.fromkeys(slots, True)
        )
        assert item.chosen == ("y", "z")
        items.append((ws.assign(keys, mask, 7 ^ mask), item))
    assert items[0][0] == items[1][0]
    cases = list(ws.compare(items))
    assert len(cases) == 2
    assert all(x["switch"]["truth"] == 2001 and x["switch"]["size"] == 94 for x in cases)
    doc = ws.summarize(cases, "switch")
    assert doc["finite"]["box_correct"] == 2
    assert doc["prefix"]["any_wrong"] == 0
