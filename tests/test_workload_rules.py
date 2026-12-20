"""Check finite-population outcomes without assuming independent deadline votes."""

import importlib
import itertools
import random
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from kernsight import deadlines as dd
from kernsight import minimal, pilot
from kernsight import policy_controls as pc
from kernsight import workload_rules as wr


def test_small_exact_sequences():
    source = random.Random(1729)
    for w in (2, 3, 4):
        for n in (2, 3, 4, 5):
            for k in range(1, n + 1):
                for _ in range(6):
                    goals = [source.randrange(1 << w) for _ in range(4)]
                    yes = sum(
                        all(sum(bool(event & 1 << i) for i in sample) >= k for event in goals)
                        for sample in itertools.product(range(w), repeat=n)
                    )
                    assert wr.probability_count(n, k, w, wr.minimal(goals)) == yes
    # The marginals are identical but the two events cannot both win.
    assert wr.probability_count(13, 10, 2, (1, 2)) == 0
    assert wr.probability_count(13, 10, 2, (1,)) == 378


def test_uniform_cases():
    # All deadlines need both edits. One edit also works without gates 1, 2.
    x = wr.Population(3, ((-1,) * 2, (1,) * 2, (-1,) * 2, (7,) * 2))
    assert x.available() == (1, 1, 0, 0)
    result = x.calculate()
    assert result["other_rule"] == 2**19
    assert result["boundary_true"] == result["gain"] == 2**19
    assert result["switch_true"] == result["fixed_true"] == 0
    # A tie makes the total-only goal undecidable even though the anchor is settled.
    y = wr.Population(3, ((-1, -1), (3, -1), (-1, -1), (7, 7)))
    assert y.available() == (1, 0, 0, 0)
    assert y.calculate()["boundary_true"] == 0


def block(width, table, idx, token):
    current = (200,) * width
    values = {0: current}
    for a in range(1, len(table)):
        m = table[a][idx]
        values[a] = current if m < 0 else tuple(1 if m & (1 << i) else 51 for i in range(width))
    return pilot.Block(token, tuple(values), values, dict.fromkeys(values, True))


@pytest.mark.parametrize("candidates", [2, 3])
def test_indices_against_explicit_trial(candidates):
    source = random.Random(812 + candidates)
    for _ in range(26):
        width, w = 4, 5
        top = (1 << width) - 1
        cells = [(-1,) * w] + [
            tuple(source.choice([-1, top, top, source.randint(1, top)]) for _ in range(w))
            for _ in range(1, (1 << candidates))
        ]
        pop = wr.Population(width, cells)
        pilot_counts = Counter(
            pop.propose(order) for order in itertools.product(range(w), repeat=3)
        )
        assert pilot_counts == pop.pilots()
        rank = tuple(range(candidates))
        target = minimal.Target((50,) * width, (0, 1))
        for _ in range(6):
            ids = [source.randrange(w) for _ in range(3)]
            rows = [block(width, cells, j, i) for i, j in enumerate(ids)]
            answers = pc.proposals(rows, target, rank, allow_open=False)
            compressed = pop.propose(ids)
            assert bool(compressed) == bool(answers)
            if not compressed:
                continue
            for name, rule in zip(wr.METHODS, compressed, strict=True):
                assignment = tuple(rule.lookup(j) for j in range(1 << width))
                assert answers[name] == assignment
                counts = pc.Counts(
                    [block(width, cells, i, i + 4) for i in range(w)],
                    target,
                    tuple(range(1, len(cells))),
                )
                expected = counts.confirms(
                    assignment, w // 2 + 1, dict.fromkeys(range(1, len(cells)), True)
                )
                assert pop.decision(rule).correct == expected
            fixed = dd.plan(rows, target, rank)
            assert compressed[-1] == fixed.rule
            n, k = wr.horizon(candidates, fixed.rule.default)
            samples = [source.randrange(w) for _ in range(n)]
            holds = [block(width, cells, j, 10 + i) for i, j in enumerate(samples)]
            eligible = fixed.confirm(holds, dict.fromkeys(fixed.arms, True)).level >= 1
            events = pop.decision(compressed[-1]).events
            assert eligible == all(
                sum(bool(goal & (1 << j)) for j in samples) >= k for goal in events
            )


def test_exact_decimal_aggregation_and_strict_threshold(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    m = importlib.import_module("operation_data")
    values = np.array([[[100] * 10, [80] * 10, [79] * 10, [60] * 10]], dtype=np.int64)
    assert m.masks(values, "equal").tolist() == [[-1, -1, 1023, 1023]]
    assert m.aggregate(values, "normalized").tolist() == [[16666670, 13333330, 13166670, 10000000]]
    huge = values * 100000000000
    assert m.masks(huge, "equal").tolist() == m.masks(values, "equal").tolist()
    assert m.aggregate(huge, "normalized").tolist() == m.aggregate(values, "normalized").tolist()
    values[0, 1, :] = 0
    with pytest.raises(ValueError):
        m.masks(values, "equal")
