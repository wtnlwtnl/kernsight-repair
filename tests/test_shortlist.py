import itertools

import pytest

from kernsight import pilot, shortlist
from kernsight.minimal import Target

TARGET = Target((80, 80, 80), (2, 0), local=False)


def rows(hits, invalid=(), speeds=None):
    return [
        pilot.Block(
            i,
            tuple(range(8)),
            {m: ((speeds or {}).get(m, 60) if m in hits else 100,) * 3 for m in range(8)},
            {m: not (i == 0 and m in invalid) for m in range(8)},
        )
        for i in range(3)
    ]


def test_search_when_full_reversal_is_bad():
    batch = rows({2, 3, 5})
    rank = (2, 0, 1)
    for method, value in {
        "size": 2,
        "ddmin": 0,
        "delete": 0,
        "pairs": 5,
        "fallback": 5,
        "fastest": 2,
    }.items():
        answer = shortlist.propose(method, batch, TARGET, rank, "separate")
        assert answer.choice.mask == value
        assert answer.sequential_pilot <= answer.choice.executions
    faster = rows({2, 3}, speeds={3: 30})
    assert shortlist.propose("fastest", faster, TARGET, rank, "pass").choice.mask == 3


def test_sole_winner_with_output_loss():
    for method in shortlist.RULES:
        assert not shortlist.propose(method, rows({1}, (1,)), TARGET, (0, 1, 2), "pass").choice.mask
    with pytest.raises(ValueError):
        shortlist.propose("physical", rows(set()), TARGET, (0, 1, 2), "joint")


def test_every_deterministic_pilot():
    for values in itertools.product((True, False), repeat=7):
        hits = {i + 1 for i, yes in enumerate(values) if yes}
        batch = rows(hits)
        for method in shortlist.RULES:
            result = shortlist.propose(method, batch, TARGET, (0, 1, 2), "separate")
            m = result.choice.mask
            assert not m or (m < 7 and m in hits)
            assert len(result.queries) == len(set(result.queries)) <= 7
            assert result.sequential_pilot <= result.choice.executions <= 24
            if method in ("pairs", "fallback", "size", "fastest"):
                assert bool(m) == bool(hits - {7})
            if method.startswith("delete"):
                assert bool(m) == bool(7 in hits and hits & {3, 5, 6})
            if method.startswith("ddmin"):
                assert bool(m) == bool(7 in hits and hits - {7})
            if m and method != "fastest":
                assert not any(k in hits for k in pilot.subsets(m) if k != m)
