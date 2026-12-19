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
