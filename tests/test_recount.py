"""Boundary conditions of the independent standard-library replay."""

from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def plain(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("recount")


def test_same_channel_and_strict_alarm(plain):
    x = [[100, 100, 100]] * 16 + [
        [150, 100, 100],
        [151, 100, 100],
        [100, 151, 100],
        [100, 170, 100],
    ]
    x += [[100, 100, 100]] * 8
    tick, rank, caps = plain.alarm(x, 16, (1, 1, 1), (1, 1, 1))
    assert tick == 19 and rank[0] == 1 and caps == [150] * 3


def test_miss_is_valid_and_minimal(plain):
    caps = (40, 40, 40)
    row = {
        0: ((60, 60, 30), True),
        1: ((40, 40, 40), True),
        2: ((40, 50, 5), False),
        3: ((40, 40, 5), True),
    }
    assert plain.votes([row], 1, 7, caps) == (1, 1, 0)  # exactly twenty percent is insufficient
    assert plain.votes([row], 3, 7, caps) == (1, 1, 1)
    assert not plain.accept([row], {7: 3}, caps, 1, 1)
    row[2] = ((40, 50, 5), True)
    assert plain.accept([row], {7: 3}, caps, 1, 1)
    assert not plain.accept([row], {7: 3}, caps, 1, 1, {3})


def test_no_backfilling_an_early_stop(plain):
    row = {0: ((100, 100, 100), True), 1: ((30, 40, 50), True)}
    with pytest.raises(ValueError, match="Unresolved"):
        plain.evaluate(dict.fromkeys(range(8), 1), [row] * 25, [row] * 20, (100, 100, 100), set())
    assert not plain.evaluate(
        dict.fromkeys(range(8), 1), [{**row, 1: row[0]}] * 9, [row] * 20, (100, 100, 100), set()
    )[1]


def test_check_catches_an_individual_flip(plain):
    one = dict.fromkeys(range(8), 1)
    ref = {
        "active": True,
        "alternatives": {
            "fixed": {"mapping": [1] * 8, "budget": {"report": True}, "supported": True}
        },
    }
    with pytest.raises(ValueError, match="Disagreement"):
        plain.check(ref, True, {"fixed": (tuple(one.values()), True, False)}, False)
