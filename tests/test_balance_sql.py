"""Design and accounting checks independent of machine speed."""

from fractions import Fraction

import pytest

from scripts import balance_sql_trial as data


def costs():
    return [[Fraction(100_000), Fraction(10_000)] for _ in range(8)]


def test_every_pair_and_profile_is_kept():
    cases = data.design(costs())
    assert len(cases) == 196
    for i in range(28):
        local = [s for s in cases if s["pair"] == i]
        assert len(local) == 7
        assert sum(s["control"] for s in local) == 1
        assert len({s["change"] for s in local}) == 1
        assert len({tuple(s["positions"]) for s in local}) == 1
        assert len({(s["bonus"], s["skew"]) for s in local}) == 6
    for s in cases:
        a, b, c, d = s["columns"]
        old = data.schema(s, -1)
        assert old & (1 << a) and old & (1 << b) and not old & (1 << c) and not old & (1 << d)
        assert len({a, b, c, d}) == 4
        masks = {data.schema(s, m) for m in range(7)}
        if s["control"]:
            assert masks == {old}
        else:
            assert len(masks) == 7 and old not in masks
            assert data.schema(s, 7) == old
            for pos, j in enumerate(s["positions"]):
                assert data.schema(s, 0) ^ data.schema(s, 1 << pos) == 1 << s["columns"][j]
        assert bool(s["calls"][2]) == bool(s["bonus"])
        assert not s["flags"]
        ticket = [(t, len(order)) for tag, t, order in data.calendar(s) if tag != "guard"]
        assert len({t for t, _ in ticket}) == len(ticket)
        assert sum(n for _, n in ticket) == 3 + s["change"] + 12 + 427 * int(not s["control"])


def test_rounded_counts_failure_kept_and_missing_arm_rejected():
    assert data.number(Fraction(9, 2), [], "Q") == 5
    assert data.number(Fraction(4, 3), [], "Q") == 1
    assert data.number(Fraction(5000), [], "Q") == 4096
    c = costs()
    c[0] = [Fraction(100), Fraction(250)]
    row = next(s for s in data.design(c) if 0 == s["columns"][0])
    assert row["calls"][0] == 1 and "A-infeasible" in row["flags"]
    with pytest.raises(ValueError):
        data.check_record(row, {"spec": row, "log": []})


def test_use_wall_calibration_after_warmups():
    records = []
    for i, j, order in data.setup_order():
        records.append([i, j, order, [[8000 if not j else 6400 + 64 * z, 30] for z in order]])
    assert data.slot_cost(records) == [[Fraction(100), Fraction(101)]] * 8
    records[0][2].reverse()
    with pytest.raises(ValueError):
        data.slot_cost(records)
