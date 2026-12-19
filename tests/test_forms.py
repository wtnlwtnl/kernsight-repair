import hashlib
from pathlib import Path

import pytest

from kernsight import choiceguard as c
from kernsight import matched as m


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import forms_trial as t

    return t


def test_preview_keeps_fallback_and_does_not_apply_edits():
    raw = b'''from django.utils.functional import Promise
def normalize_choices(value, *, depth=0):
    """choices"""
    from django.db.models.enums import ChoicesMeta
    match value:
        case _:
            pass
    try:
        return iter(value)
    except Exception:
        return value
'''
    sig = hashlib.sha256(raw).hexdigest()
    for variant in c.ROLES[:3]:
        e = c.propose(raw, c.MODULE, variant, sig)
        assert e.scope == variant and e.expected == sig
        assert b"match value" in e.restored and e.restored.endswith(b"return value\n")
        assert e.restored.index(b'"""') < e.restored.index(b"if ")
        assert (b"for pair in" in e.restored) == (variant != "leaf")
    with pytest.raises(ValueError, match="stale"):
        c.propose(raw + b"\n", c.MODULE, "leaf", sig)
    wrong = raw.replace(b"depth=0", b"depth=2")
    with pytest.raises(ValueError, match="different review"):
        c.propose(wrong, c.MODULE, "pairs", hashlib.sha256(wrong).hexdigest())


def observations(elapsed, base=0):
    return [
        m.Sample(
            i,
            tuple(elapsed),
            elapsed,
            {k: v is not None and elapsed[0] is not None for k, v in elapsed.items()},
        )
        for i in range(base, base + 16)
    ]


def test_subset_must_have_a_real_comparable_measurement():
    target = m.Program(185)
    family = {0: 230, 1: 202, 2: 201, 3: 169}
    program = observations(family)
    pick = m.choose(program, target, compose=True)
    assert pick["confirmed"] == 3 and pick["executions"] == 64
    # Failing smaller run cannot establish non-necessity or necessity.
    broken = observations({**family, 1: None})
    assert not m.choose(broken, target, compose=True)["nominee"]
    assessment = m.score(broken, target, (1, 2, 3))
    assert assessment[3]["majority"] and not assessment[3]["minimal"]
    assert assessment[3]["witnesses"] == 0 and not assessment[1]["valid"]
    broken[0] = program[0]
    with pytest.raises(ValueError, match="disjoint"):
        m.choose(program[:4] + broken[:12], target, compose=True)
    assert not m.choose(observations({**family, 0: None}), target, compose=True)["confirmed"]
    assert not m.choose(program, target, compose=False)["confirmed"]


def test_call_failure_and_competing_alternative():
    target = m.Program(110)
    work = observations({0: 200, 1: 120, 2: 90})
    d = m.choose(work, target, compose=False)
    assert d["nominee"] == d["confirmed"] == 2 and d["executions"] == 35
    work[5] = observations({0: 200, 1: 80, 2: None}, 5)[0]
    d = m.choose(work, target, compose=False)
    assert d["nominee"] == 2 and not d["confirmed"] and d["executions"] == 15
    with pytest.raises(ValueError, match="Invalid measurement"):
        m.Sample(7, (0, 1), {0: None, 1: 40}, {0: True, 1: True})


def test_intersection_of_successes_and_missing_imports(study):
    def trial(states):
        return {
            "exit": int("error" in states.values()),
            "seen": {k: [v, "ValueError" if v == "error" else ""] for k, v in states.items()},
            "sources": {k: f"sample.py::{k}" for k in states},
        }

    x = trial({"a": "ok", "b": "ok", "c": "ok"})
    y = trial({"a": "ok", "b": "ok", "c": "skipped"})
    z = trial({"b": "error", "c": "ok"})
    result = study.protect({"new": [x, y], "old": [z, z]}, {"sample.py::a"})
    assert result["witnesses"] == 2 and result["stable_changed"] == 1
    assert result["outcomes"]["old"]["by_type"] == {"missing": 1, "error": 1}
    assert result["outcomes"]["old"]["modules"] == ["sample.py"]


def test_sessions_require_distinct_seeds_and_new_assessment(study):
    _, _, trials = study.schedule()
    assert len(trials) == 3 and len({z[0] for z in trials}) == 3
    plan = trials[0]
    commands = []
    for cmd in plan[2]:
        # A pair wins only on decision inputs. The extra session changes no decision.
        outcome = []
        for name in cmd[2]:
            good = name == "combined" and cmd[0] == "decision"
            outcome.append([50 if good else 110, "f" * 64])
        commands.append([cmd, outcome])
    row = study.decisions(
        plan,
        [*plan[:2], commands],
        m.Program(80),
        {"combined": {"lost": 1}},
        {"combined": {"clean": True}},
    )
    assert row["veto"] and not row["retained"] and row["timing_choice"] == "combined"
    assert row["held"]["combined"]["hits"] == 0
    assert all(z["combined"]["n"] == 5 for z in row["years"].values())
    commands[-1][1][0][1] = ""
    with pytest.raises(ValueError, match="date output"):
        study.decisions(plan, [*plan[:2], commands], m.Program(80), {}, {})
