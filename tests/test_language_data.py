"""Source partitions and transport validation with no external data."""

import gzip
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def mod(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("language_data")


def test_methods(mod):
    old = b"class _Stream:\n    def read(self): return 2\n    def _read(self): return 3\n    def __read(self): return 4\n"
    new = (
        old.replace(b"2", b"12")
        .replace(b"3", b"13")
        .replace(b": return 4", b":\n        return 14")
    )
    parts = mod.variants(old, new)
    assert parts[0] == old
    assert parts[7] == new
    assert parts[1] == old.replace(b"2", b"12")
    assert parts[6] == new.replace(b"12", b"2")
    with pytest.raises(ValueError):
        mod.variants(old, new + b"# Extra code\n")


def test_flag(mod):
    code = (mod.START + mod.UNTIL).encode()
    assert mod.repair(code) == (mod.START + mod.TAG + mod.UNTIL).encode()
    with pytest.raises(ValueError):
        mod.repair(code * 2)
    with pytest.raises(ValueError):
        mod.repair(mod.repair(code))


def test_transport(mod, monkeypatch):
    raw, gz = mod.transfer("example.tar.gz", b"abcdef")
    assert gzip.decompress(gz) == raw
    info = mod.inspect(raw)
    assert info["members"] == 1 and info["total"] == 6 and info["maximum"] == 6
    assert mod.inspect(mod.transfer("other.tar.gz", b"abcdef")[0])["digest"] != info["digest"]
    assert mod.inspect(mod.transfer("example.tar.gz", b"abcdex")[0])["digest"] != info["digest"]
    monkeypatch.setattr(mod, "MAX_MEMBER", 5)
    with pytest.raises(ValueError, match="large-entry"):
        mod.inspect(raw)
    with pytest.raises(ValueError, match="large-artifact"):
        mod.transfer("example.tar.gz", b"abcdef")


def test_tiny_limit(mod, tmp_path, monkeypatch):
    source = tmp_path / "file.tar.gz"
    source.write_bytes(gzip.compress(b"123456789"))
    monkeypatch.setattr(mod, "UNPACK", 8)
    with pytest.raises(ValueError, match="large-stream"):
        mod.pair(tmp_path, source.name, "package")


def test_fixed_manifest(mod):
    rows = mod.manifest()
    assert len(rows) == 23
    assert (
        sum(r["bytes"] <= mod.MAX_MEMBER for r in rows.values() if r["category"] == "project") == 10
    )


@pytest.mark.parametrize("chunks", [False, True])
@pytest.mark.parametrize("compressed", [False, True])
def test_alternate_readings(mod, compressed, chunks):
    import tarfile

    child = importlib.import_module("language_child")
    raw, gz = mod.transfer("example.tar.gz", bytes(range(251)) * 733)
    ref = mod.inspect(raw)
    run = child.consume(tarfile, gz if compressed else raw, compressed, chunks)
    assert run["ns"] > 0 and run["count"] == 1 and run["digest"] == ref["digest"]


def test_non_pgo_and_isolation(mod):
    build = importlib.import_module("language_build")
    assert "--enable-optimizations" not in build.commands()[0]
    cmd, env = build.runtime(Path("/private/py"), Path("/private/tar"))
    assert "--unshare-all" in cmd and "--bind" not in cmd
    assert env["PYTHONPATH"] == "/module" and "PYTHONHOME" not in env


def test_reading_order_and_size(mod, monkeypatch):
    import tarfile

    child = importlib.import_module("language_child")
    with pytest.raises(ValueError, match="stage order"):
        child.trial("package", [0, 0])
    stream, _ = mod.transfer("input", b"1234")
    monkeypatch.setattr(child, "MEMBER", 3)
    with pytest.raises(ValueError, match="Invalid size"):
        child.consume(tarfile, stream, False, True)
