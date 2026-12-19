import importlib.util
import json
from pathlib import Path

import pytest

from kernsight import profiles
from kernsight.cli import main

ROOT = Path(__file__).resolve().parents[1]


def samples(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    args = [old, new]
    for folder, cost, expression in [(old, 0.1, "x"), (new, 1.5, "x + 3")]:
        (folder / "orders.py").write_text(
            "raise RuntimeError('must not import')\ndef run(x):\n    return " + expression + "\n"
        )
        p = tmp_path / (folder.name + ".json")
        p.write_text(
            json.dumps(
                {
                    "format": profiles.FORMAT,
                    "files": profiles.hashes(folder, ["orders.py"]),
                    "request": "one",
                    "frames": [["orders.py", 2, "run", 0.04, cost]],
                }
            )
        )
        args.append(p)
    return args


def test_preview_is_read_only_and_validates_stale_input(tmp_path, capsys):
    old, new, p, q = samples(tmp_path)
    main(
        [
            "propose",
            "--previous",
            str(old),
            "--current",
            str(new),
            "--before",
            str(p),
            "--after",
            str(q),
        ]
    )
    r = json.loads(capsys.readouterr().out)
    assert r["status"] == "replay_required" and not r["applied"]
    assert r["candidate"]["scope"] == "function" and "return x + 3" in r["candidate"]["diff"]
    assert "return x + 3" in (new / "orders.py").read_text()
    (new / "orders.py").write_text("def run(x): return x\n")
    with pytest.raises(ValueError, match="hashes"):
        profiles.preview(old, new, p, q)


def test_profiles_agree_on_request_and_timing(tmp_path):
    args = samples(tmp_path)
    p = args[-1]
    d = json.loads(p.read_text())
    p.write_text(json.dumps({**d, "request": "other"}))
    with pytest.raises(ValueError, match="same request"):
        profiles.preview(*args)
    d["frames"][0][-1] = 0
    p.write_text(json.dumps(d))
    with pytest.raises(ValueError, match="Invalid frame"):
        profiles.preview(*args)
    d["frames"] = []
    p.write_text(json.dumps(d))
    assert profiles.preview(*args)["status"] == "abstain"


def test_capture_and_teaching_witness():
    root = ROOT / "examples/preview"

    def load(folder):
        spec = importlib.util.spec_from_file_location("x", root / folder / "orders.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.positions

    old, new = load("previous"), load("current")
    value, d = profiles.capture(root / "current", ["orders.py"], "two", lambda: new([2], [1, 2]))
    assert value == [1] and any(q[2] == "positions" for q in d["frames"])
    assert new([1], [1, 1]) == [0] and old([1], [1, 1]) == [1]


def test_duplicate_triggers_actual_undo_with_deterministic_timing(tmp_path, monkeypatch):
    root = ROOT / "examples/preview"
    spec = importlib.util.spec_from_file_location("incident", root / "incident.py")
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)

    def timings(fn, seed, duplicate=False):
        latency = 1000 if Path(fn.__code__.co_filename).parent.name == "current" else 100
        return latency, fn(*demo.inputs(seed, duplicate))

    def capture(folder, files, request, call):
        cost = 0.01 if folder.name == "current" else 0.0001
        return call(), {
            "request": request,
            "format": profiles.FORMAT,
            "files": profiles.hashes(folder, files),
            "frames": [["orders.py", 1, "positions", 0.0, cost]],
        }

    monkeypatch.setattr(demo, "timed", timings)
    monkeypatch.setattr(demo.profiles, "capture", capture)
    r = demo.replay(tmp_path)
    assert r["status"] == "rolled_back" and r["original_binding_restored"]
    assert r["screen"]["reason"] == "verified" and r["audit"]["reason"] == "output_changed"
    assert r["duplicate_example"] == {"current": 0, "candidate": 1}
    assert r["first_index_for_duplicate"] == 0
