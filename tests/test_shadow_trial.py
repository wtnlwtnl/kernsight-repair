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
