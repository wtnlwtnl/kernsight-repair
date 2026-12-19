import copy
import json
from pathlib import Path

import pytest

from kernsight import whole as w


def test_unknown_subset_is_not_a_witness():
    rows = [{"installed": 100, "focus": 80, "rest": 97, "previous": 50} for _ in range(10)]
    evidence = w.contrasts(rows, 75)
    assert w.choose(evidence) == "previous"
    assert w.choose(evidence, "focus") is None
    assert evidence["previous"].misses == (10, 10)
    bad = copy.deepcopy(rows)
    bad[0]["focus"] = bad[1]["focus"] = None
    e = w.contrasts(bad, 75)
    assert e["previous"].joint == 8 and w.choose(e) is None
    assert w.choose(e, "smallest") == "previous"
    bad[0]["installed"] = None
    assert not w.contrasts(bad, 75)["previous"].complete
    with pytest.raises(ValueError):
        w.contrasts(rows[:-1], 70)
    assert not w.contrasts([{"installed": 100, "previous": 80}] * 10, 100)["previous"].accepts(
        "joint"
    )


def test_independent_behavior_veto_and_final_minimality():
    row = {"installed": 100, "focus": 70, "rest": 105, "previous": 25}
    screen = w.contrasts([row] * 10, 75)
    independent = w.contrasts([row] * 20, 75)
    choice = w.choose(screen)
    assert choice == "focus"
    no = w.decision("joint", choice, screen, 0, {})
    assert no["no_witness"] and no["confirmed"] and not no["veto"]
    veto = w.decision("joint", choice, screen, 3, {"focus": 1})
    assert not veto["kept"] and veto["veto"]
    yes = w.decision("joint", choice, screen, 3, {"focus": 0})
    assert w.assess(yes, independent)["minimal"]
    full = w.decision("release", "previous", screen, 3, {"previous": 0})
    assert w.assess(full, independent)["overreach"]


def test_construct_complementary_function_reversions_and_check_journal(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import replay_reports as r
    import report_data as d

    roots = {name: tmp_path / name for name in (*w.SMALL, w.LIVE, w.FULL)}
    path = "lib/api.py"
    for key, number in [(w.LIVE, 2), (w.FULL, 1)]:
        root = roots[key]
        (root / "lib").mkdir(parents=True)
        (root / path).write_text(
            f"def f():\n    return {number}\n\ndef h():\n    return {number}\n"
        )
    case = {"name": "classes", "issue": 1, "project": "example"}
    src = d.inventory(roots, case)
    seed = 22
    doc = {"name": "classes", "sources": src, "seed": seed, "calls": [], "pair": None}

    def worker(role, mode, seed_, test):
        if mode == "profile":
            return {"frames": [[path, 1, "f", 0.01, 0.4 if role == w.LIVE else 0.1]]}
        if mode == "panel":
            return {"failure": "AssertionError"} if role == w.FULL else {"passed": True}
        return {"ns": {w.LIVE: 200, w.FULL: 50, "focus": 45, "rest": 215}[role]}

    book = r.Record(doc, roots, worker, tmp_path / "calls.jsonl")
    observed = r.run(book, case, seed)
    assert observed["timely"]
    plan = observed["intervention"]
    assert (
        plan["hit"]["symbol"] == "f" and plan["active"] == "focus" and plan["split"] == "function"
    )
    assert plan["policies"]["joint"]["minimal"]
    assert plan["policies"]["release"]["veto"]
    assert (
        roots["focus"] / path
    ).read_text() == "def f():\n    return 1\n\ndef h():\n    return 2\n"
    assert (
        roots["rest"] / path
    ).read_text() == "def f():\n    return 2\n\ndef h():\n    return 1\n"
    assert r.run(r.Record(json.loads(json.dumps(doc))), case, seed) == observed
    doc["calls"][-1]["request"][2] += 1
    with pytest.raises(ValueError, match="Mismatched"):
        r.run(r.Record(doc), case, seed)
