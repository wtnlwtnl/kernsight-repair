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
