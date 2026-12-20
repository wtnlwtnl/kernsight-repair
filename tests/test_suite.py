"""Two shared sites have 4 versions independent of the 32768 deadline masks."""

import importlib
from collections import Counter
from pathlib import Path

import pytest


@pytest.fixture
def suite(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("suite_trial")


def test_suite_schedule(suite):
    specs = suite.cases()
    assert len(specs) == 80 and suite.BINDING == (0, 1023, 31744, 32767)
    assert Counter((s["cell"], s["sham"]) for s in specs) == {
        (c, sham): (4 if sham else 16) for c in suite.CHANGES for sham in [True, False]
    }
    observed = set()
    for s in specs:
        rows = list(suite.schedule(s))
        assert 20 <= s["change"] <= 28
        assert Counter(phase for phase, *_ in rows) == {
            "warm": 3,
            "monitor": s["change"] + 12,
            "decision": 19,
            "held": 64,
            "check": 4,
        }
        for i, (phase, v, token, order, timed) in enumerate(rows):
            assert v == (s["release"] if s["sham"] or i >= 3 + s["change"] else "1.44.2")
            assert sorted(order) == ([0] if phase in ("warm", "monitor") else list(range(4)))
            if timed:
                assert token not in observed
                observed.add(token)


class Fake:
    def __init__(self, early):
        self.previous = early

    def block(self, keys, size, token, pins, timed):
        values = []
        ok = []
        for mask in pins:
            values.append(
                [
                    0 if not timed else 10 if self.previous or mask & (1 << j) else 30
                    for j in range(len(keys))
                ]
            )
            ok.append([True] * len(keys))
        return [token, pins, values, ok]


def example(suite):
    s = next(s for s in suite.cases() if s["cell"] == "primary" and not s["sham"])
    return s, suite.episode(s, {"1.44.2": Fake(True), "2.0.0": Fake(False)})


def test_suite_mapping(suite):
    s, doc = example(suite)
    chart, rows, held, checks, errors = suite.parse(doc, s)
    assert chart.first("combined", "contract", 1) == s["change"] + 1
    assert len(rows) == 19 and len(held) == 64 and errors == 0
    assert checks == dict.fromkeys(range(4), True)
    assert rows[0].elapsed[1] == (10,) * 10 + (30,) * 5
    assert rows[-1].elapsed[2] == (30,) * 10 + (10,) * 5
    row = doc["log"][-1][-1]
    row[3][row[1].index(1023)][3] = False
    _, _, _, checks, errors = suite.parse(doc, s)
    assert not checks[1] and checks[2] and errors == 1


@pytest.mark.parametrize("change", ["ticket", "order", "size", "control", "incomplete"])
def test_suite_damage(suite, change):
    s, doc = example(suite)
    record = doc["log"][-5][-1]
    if change == "ticket":
        record[0] += 1
    elif change == "order":
        record[1].reverse()
    elif change == "size":
        record[2][-1].pop()
    elif change == "control":
        record[3][record[1].index(0)][0] = False
    else:
        doc["log"].pop()
    with pytest.raises(ValueError):
        suite.parse(doc, s)
