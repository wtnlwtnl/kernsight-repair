import json

import pytest

from kernsight import loopcache, profiles
from kernsight.cli import main

SOURCE = b"""calls = 0

def normalize(x):
    global calls
    calls += 1
    return 2 * x

class Model:
    @classmethod
    def run(cls, pairs):
        out = []
        for name, key in pairs:
            if key < 0:
                key = -key
            out.append((name, normalize(key)))
        return out
"""


def test_transform_reuses_field_only_and_limits_capacity():
    edit = loopcache.propose(SOURCE, "service.py", "Model.run")
    assert edit.scope == "loop-slice"
    # This synthetic program is a test fixture in the repository.
    module = {}
    exec(compile(edit.restored, "service.py", "exec"), module)  # noqa: S102 - local test fixture
    model = module["Model"]
    assert model.run([("a", 2), ("b", -3), ("c", 2)]) == [("a", 4), ("b", 6), ("c", 4)]
    assert module["calls"] == 2
    assert module["_ks_transform"].cache_info().maxsize == 128
    assert "return normalize(key)" in edit.preview
    for mode in ("method", "delete"):
        assert loopcache.propose(SOURCE, "service.py", "Model.run", mode).restored != edit.restored


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (b"if key < 0", b"if key < name"),
        (b"key = -key", b"out.append(1)"),
        (b"if key < 0", b"if key < cls.cutoff"),
        (b"key = -key", b"key[2] = 5"),
        (b"key = -key", b"continue"),
        (b"return out", b"return out, key"),
        (b"out = []", b"out = []\n        _ks_transform = 2"),
    ],
)
def test_rejects_ambiguous_or_escaping_state(a, b):
    with pytest.raises((TypeError, ValueError)):
        loopcache.propose(SOURCE.replace(a, b), "service.py", "Model.run")


def test_module_is_not_executed_and_profile_is_rechecked(tmp_path, capsys):
    flags = ["propose", "--loop-cache"]
    inputs = []
    for name, phase, cost in (("previous", "before", 0.1), ("current", "after", 0.8)):
        folder = tmp_path / name
        folder.mkdir()
        source = SOURCE.replace(b"key < 0", b"key < 1") if phase == "before" else SOURCE
        data = source + b"raise AssertionError('never import')\n"
        (folder / "service.py").write_bytes(data)
        desc = tmp_path / (phase + ".json")
        desc.write_text(
            json.dumps(
                {
                    "format": profiles.FORMAT,
                    "request": "paired",
                    "files": profiles.hashes(folder, ["service.py"]),
                    "frames": [["service.py", 9, "run", 0.05, cost]],
                }
            )
        )
        inputs.append((folder / "service.py", data))
        flags += ["--" + name, str(folder), "--" + phase, str(desc)]
    main(flags)
    doc = json.loads(capsys.readouterr().out)
    assert doc["status"] == "replay_required"
    assert not doc["applied"] and doc["requires_review"]
    assert doc["candidate"]["scope"] == "loop-slice"
    assert all(p.read_bytes() == v for p, v in inputs)
