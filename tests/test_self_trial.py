import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def st(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("self_study")


def template(st):
    return st.trial.inventory(Path(__file__).resolve().parents[1] / "results")


def test_disjoint_positions_and_unchanged_diagnostic(st):
    base = template(st)
    items = st.trial.positions(base)
    assert len(items) == 673
    for s in ("val", "test"):
        all_ids = [i for d in items for i in d[s]]
        assert len(set(all_ids)) == 5384 == len(all_ids)
        assert all(sorted(d[s]) == d[s] for d in items)
    assert [d for _, d in st.trial.requests(base)] == items[1:]
    counts = [len(spec["arms"]) for spec, _ in st.trial.requests(base)]
    assert sum(counts) == 8 * (35 + 3 * 7 + 26 * 7 + 20 * 8)


def test_activation_is_idempotent(st):
    for state in range(8):
        for change in range(8):
            result = st.trial.path(state, change)
            assert st.trial.path(result, change) == result
            assert not change & result
            assert st.trial.path(state, 0) == state
    with pytest.raises(ValueError):
        st.trial.path(-3, 0)


def answer(slow):
    t = [400 if slow & 1 else 100, 155 if slow & 2 else 100, 100]
    return {
        "wall": t,
        "cpu": t,
        "status": {k: {"ok": 8} for k in ("val", "test", "lagged")},
        "weights": "f" * 64,
        "output": [c * 64 for c in "abc"],
    }


def stream(st, mask):
    data = []
    for spec, _ in st.trial.requests(template(st)):
        if spec["transition"] != mask:
            continue
        state = 0 if spec["phase"] == "previous" else mask
        row = {
            "spec": spec,
            "values": [
                {"arm": a, "path": state & ~a, "observation": answer(state & ~a)}
                for a in spec["arms"]
            ],
        }
        data.append((spec, st.trial.check_event(row, spec)))
    return data


def test_held_only_modifies_support_not_nomination_and_execution_order(st):
    data = stream(st, 3)
    ref = st.one(3, data, "wall")
    assert ref["at"] == 24 and ref["proposal"] == 3
    assert ref["policy"] == [1, 1, 3, 3, 1, 1, 3, 3]
    assert ref["supported"] == {"anchor": True, "fixed": False, "rule": True}
    for spec, row in data:
        if spec["phase"] == "assess":
            row[3]["output"][2] = "e" * 64
    other = st.one(3, data, "wall")
    assert other["confirmation"] == ref["confirmation"]
    assert other["proposal"] == ref["proposal"] and not any(other["supported"].values())
    assert other["output_disagreements"] == 20


def test_monitor_cannot_see_what_was_reintroduced(st):
    data = stream(st, 0)
    r = st.one(0, data, "cpu")
    assert r["status"] == "silent" and "rank" not in r
    data = stream(st, 1)
    original = st.one(1, data, "wall")
    altered = st.one(2, data, "wall")
    assert original["proposal"] == altered["proposal"] == 1
    assert original["rank"] == altered["rank"] and altered["inert"] == 1
    data[16][1][0] = answer(1)
    data[17][1][0] = answer(1)
    early = st.one(1, data, "wall")
    assert early["status"] == "early" and early["cost"] == 0 and "proposal" not in early


def test_check_sequence_and_skip_accounting(st):
    spec = {"transition": 3, "phase": "assess", "arms": [0, 2]}
    rec = {
        "spec": spec,
        "values": [{"arm": a, "path": 3 & ~a, "observation": answer(0)} for a in spec["arms"]],
    }
    rec["values"][0]["observation"]["status"]["test"] = {"skipped": 1, "ok": 7}
    t = st.trial
    o = t.check_event(rec, spec)
    assert t.ok(o[0]) and not t.same(o[0], o[2])
    rec["values"][1]["path"] = 0
    with pytest.raises(ValueError, match="path"):
        t.check_event(rec, spec)
    rec["values"].reverse()
    with pytest.raises(ValueError, match="order"):
        t.check_event(rec, spec)


def test_only_validation_rows_select_weights(st, monkeypatch):
    rt = st.trial.runtime
    model = object.__new__(rt.Update)
    seen = []

    def fit(data, step, k, *, reference):
        seen.append((data, step, k, reference))
        return {"weights": {"a": 0.4}}, []

    model.tune = SimpleNamespace(
        _prepare_records=lambda x: list(x["split"]),
        _tune_weights=fit,
        _annotate_dataframe=lambda df, records, w, k, n: (records, w),
    )
    model.grid = SimpleNamespace(grid_step=0.1, top_k=5, policy_name="test")
    _, _, _, output = model.second({s: [({}, {"split": s})] for s in ("val", "test")}, True)
    assert seen == [(["val"], 0.1, 5, True)] and output["test"] == (["test"], {"a": 0.4})
