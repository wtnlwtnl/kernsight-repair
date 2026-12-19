import importlib
import json
from collections import Counter
from pathlib import Path

import pytest


@pytest.fixture
def repeat(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("repeat_mixed")


def test_same_edits_new_orientations_and_controls(repeat):
    data = repeat.census()
    assert data == list(repeat.schedule())
    for profile in repeat.PROFILES:
        cases = [s for s in data if s["profile"] == profile]
        assert Counter(s["kind"] for s in cases) == {
            "single": 168,
            "double": 168,
            "sham": 56,
            "forward": 56,
        }
        for s in cases:
            assert (s["old"] == s["installed"]) == (s["kind"] == "sham")
            assert s["expected"] == s["old"] & ~s["installed"]
        for key in repeat.KEYS:
            assert (
                sum(s["kind"] in ("single", "double") and key not in s["keys"] for s in cases)
                == 210
            )
    assert all(s["counts"] == [1, 1, 1] for s in data if s["profile"] == "one")


def test_no_record_substitution(repeat, monkeypatch):
    spec = next(s for s in repeat.schedule() if s["kind"] == "double")
    functions = {k: {"base": object(), "optimized": object()} for k in spec["keys"]}
    observed = []

    def timed(arms, counts, token):
        observed.append((arms, token))
        return (11, 22, 33), None

    monkeypatch.setattr(repeat, "execute", timed)
    monkeypatch.setattr(repeat, "prepare", lambda names, token: token)
    monkeypatch.setattr(repeat, "compare", lambda *args: True)
    doc = json.loads(json.dumps(repeat.episode(spec, functions)))
    t, main, held = repeat.inspect(doc, spec)
    assert len(main) == 30 and len(held) == 20
    start = len(t) + 3
    assert len(observed) == start + 350
    old, installed = observed[0][0], observed[start - 1][0]
    for (arms, token), mask in zip(observed[start : start + 7], main[0].order, strict=True):
        assert token == main[0].token
        assert arms == tuple((old if mask & (1 << i) else installed)[i] for i in range(3))
    doc["trials"][0] = doc["trials"][-1]
    with pytest.raises(ValueError):
        repeat.inspect(doc, spec)


@pytest.fixture
def decision(repeat):
    return importlib.import_module("replication_study")


def manual(decision):
    # Only a rollback of the first and third slot restores both local limits.
    from kernsight.jobs import Observation

    trace = [Observation((10, 10, 10), (1, 1, 1))] * 22
    trace += [Observation((40, 8, 20), (1, 1, 1))] * 12
    masks = tuple(range(7))
    data = {m: (10 if m & 1 else 40, 10 if m & 2 else 8, 10 if m & 4 else 20) for m in masks}
    rows = [decision.pilot.Block(i, masks, data, dict.fromkeys(masks, True)) for i in range(50)]
    spec = {"kind": "double", "profile": "original", "index": 42, "expected": 5, "change": 22}
    return spec, (trace, rows[:30], rows[30:])


def test_complete_assessment_on_all_three_faces(decision):
    _, (_, _, rows) = manual(decision)
    target = decision.minimal.Target((15, 15, 15), (0, 2))
    result = decision.reference(rows, target)
    assert sorted(result) == list(range(7))
    assert [k for k, v in result.items() if v.minimal] == [5]
    assert result[5].support == 20
    result = decision.reference(rows, decision.minimal.Target((15, 15, 15), (0, 2), local=False))
    assert result[5].smaller == (1,)
    assert result[3].smaller == (1,)
    assert result[5].support == 0


def test_selection_blind_to_assessment_and_simulated_cause(decision):
    spec, parts = manual(decision)
    original = list(decision.score(spec, parts, 5.0))
    assert len(original) == 4 * len(decision.NAMES)
    assert all(
        r["held_mask"] == 5 and r["verified_exact"]
        for r in original
        if r["contract"] == "local" and r["policy"].startswith("top2")
    )
    for row in parts[-1]:
        row.valid.update({m: False for m in range(1, 7)})
    invalid = list(decision.score(dict(spec, expected=3), parts, 5.0))
    assert any(row["invalid"] for row in invalid)
    assert not any(row["minimal"] for row in invalid)
    for a, b in zip(original, invalid, strict=True):
        for key in (
            "alarm",
            "contract",
            "monitor",
            "policy",
            "selected_mask",
            "held_mask",
            "executions",
        ):
            assert a[key] == b[key]
    parts[-1][-1] = parts[1][0]
    with pytest.raises(ValueError, match="50 distinct"):
        list(decision.score(spec, parts, 5.0))


def test_monitor_is_frozen(decision):
    spec, parts = manual(decision)
    results = list(decision.score(spec, parts, 1e6))
    assert all(row["alarm"] == (row["monitor"] == "fixed") for row in results)
    assert all(row["executions"] == 0 for row in results if row["monitor"] == "cusum")
    late = list(decision.score(dict(spec, change=27), parts, 5.0))
    assert all(row["early"] and row["executions"] == 0 and not row["held_mask"] for row in late)
