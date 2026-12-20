import copy
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def sample(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    mod = importlib.import_module("context_trial")

    class Alternate:
        def __init__(self, store, mode, token):
            self.token = token

        def read(self, flags):
            return (100 + flags,) * 8, flags != 1

    monkeypatch.setattr(mod.db, "Request", Alternate)
    return mod


def case(i=10, arm=3):
    return {"index": i, "old": 255, "current": 0, "mode": "direct", "arm": arm}


def test_same_common_order_and_inputs(sample):
    module = sample
    for m in (1, 3, 16, 33, 192):
        record = case(34 + m, m)
        doc = module.execute(None, record)
        periods = module.parse(doc, record)
        assert len(periods) == 3
        assert periods[0] == periods[1] == periods[2]
        assert len(periods[0]) == len({r.token for r in periods[0]}) == module.N
        assert all(
            min(r.elapsed) == 0 and set(r.order) == set(module.common(record)) for r in periods[0]
        )
        for j, part in enumerate(doc["periods"]):
            assert all(
                len(axes) == (38 if j == doc["large"] else 2 ** m.bit_count())
                for _, axes, _, _ in part
            )
            assert all(
                bool(errors) == (j == doc["large"] or bool(m & 1)) for _, _, _, errors in part
            )
        assert all(t >= 2**63 for t in module.inputs(record))


def test_changes_to_randomized_assignment_rejected(sample):
    module = sample
    assert {module.large_period(case(i)) for i in range(32)} == {0, 1, 2}
    c = case()
    doc = module.execute(None, c)
    for key in ("token", "order", "allocation", "error", "stage"):
        x = copy.deepcopy(doc)
        row = x["periods"][1][0]
        if key == "token":
            row[0] -= 1
        elif key == "order":
            row[1].reverse()
        elif key == "allocation":
            x["large"] += 1
        elif key == "stage":
            row[2][0].pop()
        else:
            row[3].append(0)
        with pytest.raises(ValueError):
            module.parse(x, c)


def test_assignment_test_enumerates_all_positions(sample):
    from itertools import product

    study = importlib.import_module("context_study")
    v = [(0, 1, 1), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 0, 0)]
    positions = [0, 0, 1, 2, 1]

    def stat(c):
        return sum(
            t[j] - sum(x for i, x in enumerate(t) if i != j) / 2 for t, j in zip(v, c, strict=True)
        )

    ref = stat(positions)
    p = study.randomization(v, positions)
    extreme = sum(abs(stat(c)) >= abs(ref) for c in product(range(3), repeat=len(v)))
    assert p["full_minus_small_mean"] == ref
    assert p["extreme"] == extreme and p["possible"] == 3 ** len(v)
    assert p["two_sided"] == extreme / 3 ** len(v)
    assert study.randomization([(1, 1, 1)] * 10, [1] * 10)["two_sided"] == 1
    assert study.randomization([(1, 0, 0)] * 4, [0] * 4)["two_sided"] == 1 / 81
    with pytest.raises(ValueError):
        study.randomization([], [])


def test_period_thresholds_and_ties(sample):
    from kernsight import pilot

    study = importlib.import_module("context_study")
    c = {**case(), "limits": [120] * 8, "statement": 501, "prior": 0}

    def measure(i, yes, smaller):
        ns = {
            m: (50,) * 8 if m == 3 and i < yes or m == 1 and i < smaller else (100,) * 8
            for m in range(4)
        }
        return pilot.Block(i, (0, 1, 2, 3), ns, dict.fromkeys(range(4), True))

    def run(yes, smaller):
        return study.evaluate(c, [measure(i, yes, smaller) for i in range(128)])

    assert run(65, 63)["statement_reason"] == "supported"
    assert run(64, 63)["statement_reason"] == "tie"
    assert run(127, 65)["statement_reason"] == "smaller_suffices"
    assert run(60, 61)["statement_reason"] == "too_slow"
    assert run(63, 65)["statement_reason"] == "both"
