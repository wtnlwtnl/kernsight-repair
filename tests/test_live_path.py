from __future__ import annotations

import hashlib
import os
from importlib import import_module
from pathlib import Path

import pytest

from kernsight import live_path


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("live_study")


def test_distinct_mutation_flags(audit):
    for key in audit.EXTRA:
        altered = dict(audit.EXTRA)
        altered[key] = None
        assert audit.compare(altered, audit.EXTRA) == [key]
    assert audit.compare({**audit.EXTRA, "distinct": 1}, audit.EXTRA) == ["distinct"]
    assert audit.compare(None, audit.EXTRA) == ["missing"]
    assert audit.compare(audit.EXTRA, audit.EXTRA) == []


def test_randomization(audit):
    trial = audit.trial
    rows = list(trial.schedule())
    assert rows == list(trial.schedule()) and len(rows) == 663
    ids = {}
    for phase, i, layout, seed, arm in rows:
        group = ids.setdefault(seed, (phase, i, layout, []))
        assert (phase, i, layout) == group[:3]
        group[3].append(arm)
    assert len(ids) == 6 + 3 * (33 + 3 + 16 + 20)
    for phase, i, _layout, arms in ids.values():
        if phase == "monitor":
            assert arms == ["previous" if i < 21 else "installed"]
        else:
            want = (
                trial.ALL
                if phase in trial.earlier.PANELS
                else (trial.ASSESS if phase == "assess" else trial.ARMS)
            )
            assert sorted(arms) == sorted(want)


def test_guard_rejects_unknown_bytes_or_labels():
    with pytest.raises(ValueError, match="revision"):
        live_path.propose(b"unknown", "P")
    for x in ("", "VP", "VV", "L", "LK"):
        with pytest.raises(ValueError, match="Expected"):
            live_path.propose(b"unknown", x)


def make_test_manager(monkeypatch, arm):
    # A small, local harness containing only the replacement anchors. This
    # test exercises the composed template without installing historical code.
    stub = (
        """import os
import contextlib
from pathlib import Path
from functools import lru_cache

class Manager:
    def __init__(self):
        self._confcutdir = None
        self._conftestpath2mod = {}
"""
        + live_path.refresh.INIT
        + """

    def scan(self, directory, rootpath):
        seen = []
"""
        + live_path.LOOP
        + """
                seen.append(self.load(conftestpath, rootpath))
        return seen

    def load(self, conftestpath, rootpath):
"""
        + live_path.IMPORTS
        + """
        self._conftestpath2mod[key] = key
        return key
"""
    )
    raw = stub.encode()
    monkeypatch.setattr(live_path.refresh, "PIN", hashlib.sha256(raw).hexdigest())
    namespace = {}
    exec(live_path.propose(raw, arm), namespace)  # noqa: S102 - local stub and patch literals only
    return namespace["Manager"]()


@pytest.mark.parametrize("arm", ["P", "V", "PV"])
def test_temp_tree_keeps_resolved_keys_after_alias_change(monkeypatch, tmp_path, arm):
    manager = make_test_manager(monkeypatch, arm)
    manager._confcutdir = tmp_path
    a, b, c = (tmp_path / name for name in ("a", "b", "c"))
    a.mkdir()
    b.mkdir()
    c.mkdir()
    x, y, z = (d / "conftest.py" for d in (a, b, c))
    assert not manager.scan(a, tmp_path)
    x.touch()
    assert manager.scan(a, tmp_path) == [x]
    os.link(x, y)
    jump = tmp_path / "link"
    jump.symlink_to(a, target_is_directory=True)
    assert manager.scan(jump, tmp_path) == [x]
    jump.unlink()
    jump.symlink_to(b, target_is_directory=True)
    assert manager.scan(jump, tmp_path) == [y]
    z.symlink_to(x)
    assert manager.scan(c, tmp_path) == [x]
    x.unlink()
    assert manager.scan(c, tmp_path) == []
    z.unlink()
    z.touch()
    assert manager.scan(c, tmp_path) == [z]
    y.unlink()
    assert not manager.scan(jump, tmp_path)
    y.mkdir()
    assert not manager.scan(jump, tmp_path)


def test_fallback_for_noncanonical_root_and_empty_keys(monkeypatch, tmp_path):
    m = make_test_manager(monkeypatch, "PV")
    link = tmp_path / "link"
    actual = tmp_path / "first"
    actual.mkdir()
    link.symlink_to(actual, target_is_directory=True)
    assert m._prefix_names(link / "conftest.py", link) == ()
    assert m._prefix_names(tmp_path / "child" / ".." / "conftest.py", tmp_path) == ()
    assert m._prefix_names(Path("child/conftest.py"), Path("child")) == ()
    assert m._prefix_names(tmp_path / "conftest.py", tmp_path / "child") == ()
    assert m._prefix_names(actual / "conftest.py", tmp_path) == (
        str(actual),
        str(actual / "conftest.py"),
    )
    assert m._prefix_names.cache_info().maxsize == m._candidate_names.cache_info().maxsize == 256
