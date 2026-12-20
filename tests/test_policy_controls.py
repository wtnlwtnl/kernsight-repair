"""The extra comparators are selected on the pilot and pay for their own union."""

from __future__ import annotations

import itertools

import pytest

from kernsight import minimal, pilot
from kernsight import policy_controls as pc

TARGET = minimal.Target((30, 30, 30), (0, 1))
RANK = (0, 1, 2)


def sample(i, *, a=(10, 10, 60), b=(90, 10, 70), c=(90, 10, 70), veto=0):
    values = {m: (90, 10, 70) for m in range(7)}
    values.update({1: a, 2: b, 4: c, 3: (10, 10, 10)})
    return pilot.Block(i, tuple(values), values, {m: m != veto or m == 0 for m in values})


def choices(**kwargs):
    return pc.proposals([sample(i, **kwargs) for i in range(3)], TARGET, RANK)


def test_one_gate_complete_and_a_veto():
    options = choices()
    assert options["fixed"] == (3,) * 8
    assert all(
        options[k] == (1, 1, 1, 1, 3, 3, 3, 3) for k in ("boundary", "restricted", "open", "switch")
    )
    x = pc.Counts([sample(i) for i in range(13)], TARGET, [1, 2, 3])
    guard = {1: True, 2: True, 3: True}
    assert x.confirms(options["boundary"], 10, guard)
    assert not x.confirms(options["boundary"], 10, {**guard, 1: False})
    assert not x.confirms(options["fixed"], 10, guard)
    y = pc.Counts([sample(i, veto=1 if i < 4 else 0) for i in range(13)], TARGET, [1, 2, 3])
    assert not y.passes(3, 7, 10)
    assert not y.confirms(options["boundary"], 10, guard)


def test_open_allows_a_candidate_elsewhere():
    o = choices(a=(90, 10, 70), c=(10, 10, 60))
    assert o["open"][:4] == (4,) * 4
    assert o["boundary"] == (3,) * 8
    assert pc.schedule(o["open"]).arms == (1, 2, 3, 4)
    assert pc.schedule(o["open"]).cost == 76


def test_dominated_labels_change_a_priority_tie():
    o = choices(a=(10, 40, 40), b=(10, 10, 50))
    assert o["restricted"][0] == 1
    assert o["boundary"][0] == 2
    assert o["boundary"] == (2, 2, 2, 2, 3, 3, 3, 3)
    assert o["switch"] != o["boundary"]


def test_budget_and_exhaustive_reference():
    assert pc.schedule(()).cost == 21
    assert pc.schedule((), candidates=2).cost == 12
    for n_arms, n, k in [(2, 26, 18), (3, 18, 13), (4, 13, 10), (5, 11, 9), (6, 8, 7), (7, 8, 7)]:
        m = pc.schedule(tuple(range(1, n_arms)))
        assert (m.n, m.k) == (n, k) and m.cost <= 80
        assert pc.schedule(m.mapping, matched=True).n == 8
    with pytest.raises(ValueError):
        pc.schedule((1, 2, 3, 4), candidates=2)
    with pytest.raises(ValueError):
        pc.schedule((1, 2, 7))
    x = pc.Counts([sample(0), sample(1), sample(2, veto=4)], TARGET, tuple(range(1, 7)))
    for a, b, c in itertools.product(range(1, 7), repeat=3):
        options = (a, b, c, 3, 3, 3, 3, 3)
        ok = all(x.passes(op, j, 2) for j, op in enumerate(options))
        assert x.confirms(options, 2, dict.fromkeys(range(1, 7), True)) == ok
