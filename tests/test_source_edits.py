import json
import os
import shutil
from pathlib import Path

import pytest

from kernsight import source_edits as src

ROOT = Path(__file__).resolve().parents[1]


def revisions(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    a = "@decorate\ndef worker(x):\n    return x+1\n\ndef busy(x):\n    return worker(x)\n"
    b = (
        "# new version\n@decorate\ndef worker(x):\n    return x+2\n\n"
        "def busy(x):\n    return worker(x)\n\n"
        "def extra():\n    return 4\n"
    )
    (old / "mod.py").write_text(a)
    (new / "mod.py").write_text(b)
    return old, new


def test_active_change_not_unedited_hot_wrapper_and_overlay_only(tmp_path):
    prior, live = revisions(tmp_path)
    candidates = src.rank(
        prior,
        live,
        ["mod.py"],
        [["mod.py", 1, "worker", 0.1, 0.5]],
        [["mod.py", 2, "worker", 0.2, 1.0], ["mod.py", 6, "busy", 0.3, 5.0]],
    )
    assert len(candidates) == 1 and candidates[0].symbol == "worker"
    assert candidates[0].increase == 0.5
    edit = src.propose(prior, live, candidates[0])
    assert edit.scope == "function" and "+    return x+1" in edit.preview
    assert b"def extra" in edit.restored
    overlay = tmp_path / "check"
    shutil.copytree(live, overlay, copy_function=os.link)
    src.stage(edit, overlay)
    assert b"x+1" in (overlay / "mod.py").read_bytes()
    assert b"x+2" in (live / "mod.py").read_bytes()
    with pytest.raises(ValueError, match="stale"):
        src.stage(edit, overlay)


def test_unmatched_function_restores_only_parent_module(tmp_path):
    prior, live = revisions(tmp_path)
    winner = src.rank(prior, live, ["mod.py"], [], [["mod.py", 9, "extra", 0.1, 1]])[0]
    edit = src.propose(prior, live, winner)
    assert not winner.compatible and edit.scope == "module"
    assert edit.restored == (prior / "mod.py").read_bytes()
    assert b"extra" not in edit.restored


def test_ambiguous_methods_are_omitted_and_signatures_must_match(tmp_path):
    prior, live = revisions(tmp_path)
    (prior / "mod.py").write_text("class A:\n    def f(self): return 1\n")
    (live / "mod.py").write_text("class A:\n    def f(self,x): return x\n")
    winner = src.rank(prior, live, ["mod.py"], [], [["mod.py", 2, "f", 0.1, 1]])[0]
    assert winner.symbol == "A.f" and not winner.compatible
    assert src.propose(prior, live, winner).scope == "module"
    (live / "mod.py").write_text("class A:\n    def f(self): return 1\n    def f(self): return 2\n")
    assert not list(src.differences(prior, live, ["mod.py"]))


def test_inert_edit_limits_paths_and_never_imports_modules(tmp_path):
    prior, live = revisions(tmp_path)
    for k in ["../other.py", "/tmp/x.py", "a//x.py", "mod.py\n", "ordinary.cpp"]:
        with pytest.raises(ValueError):
            src.resolve(prior, k)
    (live / "ln.py").symlink_to(prior / "mod.py")
    with pytest.raises(ValueError, match="Symlinks"):
        src.resolve(live, "ln.py")
    (live / "mod.py").write_text("raise RuntimeError\ndef worker(a):\n    return a\n")
    assert len(list(src.differences(prior, live, ["mod.py"]))) == 1
    with pytest.raises(ValueError, match="counters"):
        src.counters([["mod.py", 1, "f", 1.0, float("nan")]])


def test_historical_polynomial_without_loading_issue_code(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from history_worker import coefficients, materialise

    table = json.loads((ROOT / "manifests/series-input.json").read_text())
    z = coefficients(table)
    assert z == pytest.approx([1, 1, 1, 1 / 3, 1 / 12, 1 / 60, 1 / 360, -1 / 1080])
    for x in [-0.6, 0.1, 0.7, 1.3]:
        y = materialise(table, x, 21**0.5)
        assert sum(c * x**i for i, c in enumerate(z)) == pytest.approx(y)
    with pytest.raises(KeyError):
        materialise([["import", 0, 1]], 0.0, 0.0)


def test_probe_rejects_as_soon_as_margin_unreachable(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import random

    from replay_history import assess

    def same(*args):
        return {"ns": 100}

    result = assess(same, same, "x", 500, random.Random(7))
    assert result == {"accepted": False, "pairs": 2, "wins": 0, "reason": "futile"}


def test_late_witness_vetoes_and_ledger_checks_every_seed(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import replay_history as hist

    prior, current = revisions(tmp_path)
    roots = {"before": prior, "after": current, "narrow": tmp_path / "narrow"}
    doc = {
        "case": "demo",
        "changed": {"mod.py": 3},
        "definitions": [],
        "edit": None,
        "calls": [],
        "panel": {"used": ["regression::test_result"], "excluded": []},
    }

    def fake(root, source, task, mode, seed):
        if mode == "time":
            return {"ns": 100 if root == prior else 400}
        if mode == "profile":
            return {"frames": []}
        if root == prior:
            return {"failure": "AssertionError"}
        return {"passed": True}

    monkeypatch.setattr(hist, "worker", fake)
    result = hist.run(hist.Record(doc, tmp_path, roots), 93)
    assert result["timely"] and result["audit"]["accepted"]
    assert result["candidate"] == "before" and result["decision"] == "rolled_back"
    assert result["panel"]["losses"] == {"before": 1, "after": 0}
    assert hist.run(hist.Record(doc), 93) == result
    doc["calls"][-1]["request"][-1] += 1
    with pytest.raises(ValueError, match="execution order"):
        hist.run(hist.Record(doc), 93)
