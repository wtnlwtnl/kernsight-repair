import copy
import json
import sqlite3
from pathlib import Path

import pytest

from kernsight import pipelines as pl


@pytest.mark.parametrize("family", pl.FAMILIES)
def test_equal_regular_outputs_and_predeclared_boundary(family):
    def eval_one(code, regime, edge):
        x, q = pl.request(family, regime, 5391, edge)
        a, b = pl.implementations(family, code)
        state = a(x)
        try:
            return b(state, q)
        finally:
            if isinstance(state, sqlite3.Connection):
                state.close()

    for regime in pl.REGIMES:
        assert len({eval_one(i, regime, False) for i in range(4)}) == 1
        assert len({eval_one(i, regime, True) for i in range(4)}) == (
            2 if family in ("tokens", "graph", "range") else 1
        )


def test_live_veto_and_protected_holdout(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import linked_jobs as jobs

    planned = list(jobs.schedule())
    assert len(planned) == 360 and sum(s["rep"] == 4 for s in planned) == 72
    spec = next(s for s in planned if s["before"] == 3 and s["rep"] != 4)
    changed = next(s for s in planned if s["before"] == 3 and s["rep"] == 4)

    def work(versions, counts, sensitive):
        a, b = versions
        return (10 if a.args[1] else 100, 10 if b.args[1] else 100), bool(sensitive and a.args[1])

    monkeypatch.setattr(pl, "execute", work)
    monkeypatch.setattr(pl, "request", lambda family, regime, seed, edge: edge)
    row = json.loads(json.dumps(jobs.measure_episode(spec)))
    assert row["chosen"] == 3 and row["active"] == 0
    table = list(jobs.evaluate(row, spec))
    assert any(r["veto"] for r in table)
    other = copy.deepcopy(row)
    for item in other["batches"][2]:
        item[-1] = [True, False, False, False]
    assert [r["selected_mask"] for r in table] == [
        r["selected_mask"] for r in jobs.evaluate(other, spec)
    ]
    sham = json.loads(json.dumps(jobs.measure_episode(changed)))
    assert all(not v["alarm"] for v in jobs.evaluate(sham, changed))
    row["active"] = 3
    with pytest.raises(ValueError, match="Live"):
        list(jobs.evaluate(row, spec))
