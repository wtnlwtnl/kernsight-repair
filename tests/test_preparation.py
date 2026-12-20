"""Independent inputs and common random binding order in both Polars periods."""

import importlib
from pathlib import Path

import pytest

from kernsight import minimal


@pytest.fixture
def design(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("preparation_trial")


class Example:
    def __init__(self, reverse=False):
        self.reverse = reverse

    def block(self, keys, size, ticket, subset, timed):
        times = []
        valid = []
        for m in subset:
            if timed:
                # For one protocol A suffices. The other needs A and C at the anchor.
                short = (len(subset) == 1) != self.reverse
                times.append([15 if m & 1 else 120, 10, 10 if (m & 4 or short) else 40])
            else:
                times.append([0] * 3)
            valid.append([True] * 3)
        return [ticket, subset, times, valid]


def example(design, reverse=False):
    s = {
        "index": 5,
        "keys": ["G1", "J1", "G2"],
        "size": 8192,
        "sham": False,
        "onset": 22,
        "decision": design.positions(5, "decision"),
        "held": design.positions(5, "held"),
    }
    spec = s, minimal.Target((30.0, 30.0, 30.0), (0, 2)), (0, 2, 1)
    doc, seen = design.process(spec, design.Tape(s, worker=Example(reverse)), None)
    return spec, doc, seen


def test_preparation_periods(design):
    for reverse in [True, False]:
        spec, doc, (guard, pending, held) = example(design, reverse)
        assert design.parse(doc, spec) == (guard, pending, held)
        a, b = design.ORDERS if not reverse else design.ORDERS[::-1]
        # normal: shared requires AC, separate only A
        assert doc["verdicts"][a]["arm"] == 5
        assert doc["verdicts"][b]["arm"] == 1
        assert all(v["cost"] == 73 and v["level"] > 0 for v in doc["verdicts"].values())
        decision = set()
        for x, y in zip(pending[a][1], pending[b][1]):
            assert x.token == y.token
            assert x.restrict(y.order).order == y.order
            decision.add(x.token)
        assert len(held[a]) == len(held[b]) == 64
        for x, y in zip(held[a], held[b], strict=True):
            assert x.token == y.token and x.order == y.order
            assert x.token not in decision


@pytest.mark.parametrize("damage", ["order", "time", "versions", "control", "label"])
def test_pair_replay(design, damage):
    spec, doc, _ = example(design)
    if damage == "order":
        doc["log"][-1][2][0][0] += 1
    elif damage == "time":
        doc["elapsed"][0] = 0
    elif damage == "versions":
        doc["log"][0][-1].append([])
    elif damage == "control":
        _, _, blocks = doc["log"][0]
        for _, seq, _, valid in blocks:
            if 0 in seq:
                valid[seq.index(0)][0] = False
    else:
        doc["verdicts"]["separate"]["level"] = -1
    with pytest.raises(ValueError):
        design.parse(doc, spec)


def test_crossover(design):
    study = importlib.import_module("preparation_study")
    outputs = []
    for swap in (True, False):
        spec, doc, replayed = example(design, swap)
        outputs.append(study.measure(spec, doc, replayed))
    summary = study.summarize(outputs, 2)
    assert summary["same"] == 0
    for mode in design.ORDERS:
        other = next(x for x in design.ORDERS if x != mode)
        assert summary[mode]["complete"] == 2
        assert summary[mode][mode]["complete"] == 2
        assert summary[mode][other]["complete"] == 0
        assert summary[mode][mode]["nonconstant"] == 1
    assert summary["paired"]["separate"]["difference"] == 2
    assert summary["paired"]["shared"]["difference"] == -2
    assert summary["paired"]["separate"]["two_sided"] == 0.5
