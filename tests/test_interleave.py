"""Exact period randomization and schedule checks using no image library."""

from __future__ import annotations

import copy
from importlib import import_module
from itertools import product
from pathlib import Path

import pytest

from kernsight.redraw import Ballots


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("interleave_study")


def example(study, mask=3, index=11):
    n = 13 if mask == 3 else 26
    design = study.trial.layout(index, list(range(10, 10 + n)), mask)
    design.update(limits=[150.0] * 3, installed=4, ops=[0, 1, 2], choices=[mask] * 8)
    return design


class Engine:
    def block(self, ops, linked, ticket, masks, installed, timed):
        candidate = max(masks)
        assert ops == [0, 1, 2] and linked and installed == 4
        times = [[(1 if a == candidate else 10) if timed else 0] * 3 for a in masks]
        return [ticket, list(masks), times, [[0, 0, 0] for _ in masks]]


@pytest.mark.parametrize("mask", (1, 3))
def test_common_inputs_versions_and_preparation(module, mask):
    d = example(module, mask)
    t = module.trial
    assert d == example(module, mask)
    assert d["images"] != example(module, mask, 42)["images"]
    assert set(d["images"]) == set(d["original"]) | set(range(300, 500))
    order = t.tickets(d, "mixed")
    assert t.tickets(d, "repeat") == order
    for field, role in (("original", "historical"), ("reference", "random")):
        group = set(d[field])
        actual = t.tickets(d, role)
        assert actual == [x for x in order if x in group] + [x for x in order if x not in group]
    commands = list(t.calls(d))
    for ticket in d["images"]:
        offered = [a for phase, key, a in commands if key == ticket]
        assert len(offered) == 4 and offered.count(offered[0]) == 4
    for role in t.PERIODS:
        rows = [x for x in commands if x[0] == role]
        assert all(i % 9 == 0 or r[1] != t.PROBE for i, r in enumerate(rows))
        assert all(rows[i][1] == t.PROBE for i in range(0, len(rows), 9))
    result = t.collect(Engine(), d)
    guard, periods = t.parse(d, result)
    assert all(guard.values())
    a = module.audit(d, guard, periods)
    assert a["original"]["historical"] == a["reference"]["mixed"]
    assert a["original"]["historical"]["gap"] == 0
    assert a["original"]["mixed"]["held"] and a["original"]["mixed"]["confirm"]


def test_guard_failures_and_journal_tampering(module):
    case = example(module)
    t = module.trial
    item = t.collect(Engine(), case)
    for pos in (0, 4, 33):
        broken = copy.deepcopy(item)
        broken["calls"][pos][1][1].reverse()
        with pytest.raises(ValueError):
            t.parse(case, broken)
    with pytest.raises(ValueError):
        t.parse(case, item | {"duration": 1})
    row = item["calls"][0][1]
    row[3][row[1].index(3)][2] = 1
    flags, data = t.parse(case, item)
    assert flags[0] and not flags[3]
    d = module.audit(case, flags, data)
    assert not d["original"]["historical"]["confirm"]
    assert not d["original"]["historical"]["held"]
    assert d["original"]["mixed"]["gap"] == 0


def test_sign_permutation_by_enumeration(module):
    for sample in [[1], [0, 0], [0, -3, 4], [-24, 1, 73, 0, -1], [23, -23, 0], [80, 60, -40]]:
        result = module.swap(sample)
        dist = [
            sum(a * b for a, b in zip(sample, bits, strict=True))
            for bits in product((-1, 1), repeat=len(sample))
        ]
        assert result["assignments"] == len(dist)
        assert result["as_extreme"] == sum(abs(x) >= abs(sum(sample)) for x in dist)
    for bad in ([], [0, True], [0, 0.5]):
        with pytest.raises(ValueError):
            module.swap(bad)


def test_signed_largest_difference(module):
    left = Ballots(tuple(range(13)), ((1 << 3) - 1, 0))
    right = Ballots(tuple(range(13, 213)), (0, (1 << 100) - 1))
    result = module.compare(left, right, [(1, 0, True), (1, 1, True)])
    assert result["votes"] == [13, 100] and result["gap"] == result["direction"] == 1300
    assert result["confirm"] and not result["held"]
    assert result["minima"] == [10, 100]
    with pytest.raises(ValueError):
        module.compare(left, left, [])
