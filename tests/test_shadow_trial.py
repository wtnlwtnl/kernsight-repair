"""Release enrollment, hidden order, independent ticketing and lineage."""

from __future__ import annotations

from copy import deepcopy
from itertools import chain
from pathlib import Path

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import shadow_trial

    return shadow_trial


def test_full_schedule_and_tickets(trial):
    rows = trial.census()
    assert len(rows) == 448
    assert len({tuple(sorted(x["keys"])) for x in rows}) == 56
    all_tokens = set()
    for spec in rows:
        a, b, c, d = trial.plan(spec)
        assert len(a) == 3 and len(b) == 16 and len(c) == spec["change"] - 4 and len(d) == 52
        for ticket in chain(a, b, c, (u for u, _ in d)):
            for j in range(3):
                assert ticket + j not in all_tokens
                all_tokens.add(ticket + j)
        assert all(sorted(order) == list(range(7)) for _, order in d)
        assert spec["expected"] == (spec["old"] & ~spec["installed"])


@pytest.mark.parametrize("kind", ["sham", "single", "double", "forward"])
def test_both_slots_and_no_reuse(trial, kind, monkeypatch):
    spec = next(x for x in trial.schedule() if x["kind"] == kind)
    choices = [j % 2 for j in range(spec["change"] - 4)]
    functions = {k: {"base": 2, "optimized": 1} for k in spec["keys"]}
    observed = []
    monkeypatch.setattr(trial, "prepare", lambda _, t: t)

    def execute(arms, counts, token):
        observed.append(token)
        return list(arms), token

    monkeypatch.setattr(trial, "execute", execute)
    monkeypatch.setattr(trial, "compare", lambda names, a, b: a == b)
    record = trial.episode(spec, choices, functions)
    ref, pairs, rows, held = trial.inspect(record, spec, choices)
    assert len(observed) == 19 + 2 * len(choices) + 52 * 7
    old = tuple(1 if spec["old"] & (1 << i) else 2 for i in range(3))
    now = tuple(1 if spec["installed"] & (1 << i) else 2 for i in range(3))
    assert ref == [old] * 16
    for j, (x, y, ok) in enumerate(pairs, 16):
        assert y == old and x == (old if j < spec["change"] else now) and ok
    for row in rows + held:
        for a in range(7):
            assert row.elapsed[a] == tuple(old[i] if a & (1 << i) else now[i] for i in range(3))
    assert len(rows) == 32 and len(held) == 20
    for part, idx, bad in (
        ("slots", 1, 1),
        ("slots", 2, [1, 2, 0]),
        ("slots", 4, 1),
        ("trials", 0, held[-1].token),
        ("trials", 1, [0, 2]),
    ):
        damaged = deepcopy(record)
        damaged[part][0][idx] = bad
        with pytest.raises(ValueError):
            trial.inspect(damaged, spec, choices)


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import shadow_study

    return shadow_study


def synthetic(trial, *, m=4):
    # Only reversing the first stage is necessary for the job. A deadline
    # on the second stage needs both reversals.
    base = (100, 100, 100)
    current = (800, 160, 70)
    before = [(base, base, True)] * m
    after = [(current, base, True)] * 12
    blocks = []
    for t in range(52):
        shots = {
            a: tuple(base[i] if a & (1 << i) else current[i] for i in range(3)) for a in range(7)
        }
        blocks.append(trial.Block(t, tuple(range(7)), shots, dict.fromkeys(range(7), True)))
    spec = {"index": 0, "change": 16 + m, "kind": "double", "expected": 3, "counts": [1, 1, 1]}
    return spec, ([base] * 16, before + after, blocks[:32], blocks[32:])


@pytest.mark.parametrize("m", [4, 8, 9, 12])
def test_shift_keeps_correct_alarm_and_edits(study, trial, m):
    raw = study.one(*synthetic(trial, m=m))
    result = raw["algorithms"]
    row = result["coupled"]
    assert row["t"] == m + 8 and row["rank"][:2] == [0, 1]
    assert row["choice"] == 3 and row["level"] > 0 and row["range_supported"]
    assert row["monitor"] == 2 * (m + 8)
    assert row["decision"] == (73 if m <= 8 else 77)
    assert (row["n"], row["k"]) == ((13, 10) if m <= 8 else (14, 11))
    for name in (
        "coupled",
        "paired_rank",
        "prefix",
        "constant",
        "loose",
        "split",
        "bet",
        "fast",
        "two",
        "three",
        "rank",
        "two_full",
    ):
        assert study.win(result[name])
        assert not study.win(result[name], "fixed")
    assert study.counts([raw], "coupled")["hit_set"] == 1


def test_sham_and_early_are_distinct(study, trial):
    spec, (r, p, b, h) = synthetic(trial, m=11)
    late = study.one(dict(spec, kind="sham", expected=0), (r, p, b, h))
    x = study.counts([late], "coupled")
    assert x["alarm_in_null"] == 1 and x["early"] == 0
    bad = study.one(spec, (r, [p[-1]] * len(p), b, h))
    row = bad["algorithms"]["coupled"]
    assert row["t"] == 8 and row["decision"] == 0 and row["rank"] == []
    silent = study.one(spec, (r, [p[0]] * len(p), b, h))
    row = silent["algorithms"]["coupled"]
    assert row["t"] is None and row["decision"] == 0
    assert row["monitor"] == len(p) * 2


def test_future_mismatch_cannot_revoke_a_decision(study, trial):
    spec, (r, p, b, h) = synthetic(trial)
    clean = study.one(spec, (r, p, b, h))["algorithms"]["coupled"]
    p[-1] = (p[-1][0], p[-1][1], False)
    assert study.one(spec, (r, p, b, h))["algorithms"]["coupled"] == clean
    p[0] = (p[0][0], p[0][1], False)
    missed = study.one(spec, (r, p, b, h))["algorithms"]["coupled"]
    assert missed["disagreement"] and missed["decision"] == 0
    with pytest.raises(ValueError):
        study.confirm(b, [b[0], *h[1:]], (0, 1, 2), (150, 150, 150), "coupled", 12)


def test_held_or_unused_never_enters_a_trigger(study, trial):
    spec, (r, p, b, h) = synthetic(trial)

    def make_broken(rows):
        return [
            trial.Block(a.token, a.order, dict.fromkeys(range(7), (800, 160, 70)), a.valid)
            for a in rows
        ]

    live = study.one(spec, (r, p, b, h))["algorithms"]
    damaged = study.one(spec, (r, p, b, make_broken(h)))["algorithms"]
    for key in live:
        for field in live[key].keys() - {"held", "range_supported"}:
            assert live[key][field] == damaged[key][field]
        assert not study.win(damaged[key])
    other = b[:16] + make_broken(b[16:])
    assert study.one(spec, (r, p, other, h))["algorithms"]["coupled"] == live["coupled"]
    no = study.one(spec, (r, p, make_broken(b), h))["algorithms"]["coupled"]
    assert no["decision"] == 21 and no["choice"] == 0


def test_fixed_slot_probability(study):
    from fractions import Fraction
    from itertools import product

    for d in (2, 3):
        for eligible in product((False, True), repeat=5):
            n = 0
            for flips in product((0, 1), repeat=5):
                votes = "".join(str(i * int(e)) for i, e in zip(flips, eligible, strict=True))
                n += int("1" * d in votes)
            assert study.no_assignment(eligible, d) == Fraction(n, 32)
