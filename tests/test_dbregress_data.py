"""Artificial diffs and fake compilation outcomes. No third-party code is needed."""

import importlib
import io
import tarfile
from pathlib import Path

import pytest


@pytest.fixture
def mod(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("dbregress_data"), importlib.import_module("dbregress_build")


def test_order_and_absence(mod):
    d, _ = mod
    old = {"src/z.c": b"last", "src/a.h": b"first", "src/test2.c": b"old", "README": b"old"}
    new = {"src/z.c": b"same", "ext/fts3/t.c": b"new", "src/test2.c": b"new"}
    units = d.units(old, new)
    assert [p["file"] for p in units] == ["ext/fts3/t.c", "src/a.h", "src/z.c"]
    assert d.replace(old, new, units, [0, 1, 2]) == {
        "ext/fts3/t.c": None,
        "src/a.h": b"first",
        "src/z.c": b"last",
    }
    with pytest.raises(ValueError):
        d.replace(old, new, units, [1, 1])


@pytest.mark.parametrize("gap,blocks", [(0, 1), (6, 1), (7, 2), (50, 2)])
def test_context_gap_and_reverse_offsets(mod, gap, blocks):
    d, _ = mod
    sep = b"".join(f"keep{i}\r\n".encode() for i in range(gap))
    a = b"early\n" + sep + b"old end"
    b = b"first\nadded\n" + sep + b"new end\n"
    before = {"src/z.c": a}
    after = {"src/z.c": b}
    items = d.units(before, after)
    assert len(items) == blocks
    assert d.replace(before, after, items, range(blocks)) == before
    if blocks == 2:
        assert d.replace(before, after, items, [0])["src/z.c"] == b"early\n" + sep + b"new end\n"
        assert (
            d.replace(before, after, items, [1])["src/z.c"] == b"first\nadded\n" + sep + b"old end"
        )


def test_earlier_groups_get_remainder(mod):
    d, _ = mod
    assert d.partitions(7, 3) == [[0, 1, 2], [3, 4], [5, 6]]
    assert d.partitions(5, 3) == [[0, 1], [2, 3], [4]]
    for n, k in [(0, 0), (1, 2), (0, 1)]:
        with pytest.raises(ValueError):
            d.partitions(n, k)


def test_build_selection_never_reads_a_latency(mod):
    _, b = mod
    history = []

    def compiler(ids):
        history.append(ids)
        return {"key": str(ids), "ok": len(ids) > 1}

    groups, variants = b.choose(4, compiler)
    assert history[:2] == [(0, 1), (2,)]
    assert groups == [[0, 1], [2, 3]]
    assert variants == {"1": "(0, 1)", "2": "(2, 3)", "3": "(0, 1, 2, 3)"}
    assert b.choose(3, lambda _: {"ok": False}) == ([], {})


@pytest.mark.parametrize(
    "name,kind",
    [
        ("sqlite-rev/../x", tarfile.REGTYPE),
        ("other/src/a.c", tarfile.REGTYPE),
        ("sqlite-rev/src/name", tarfile.SYMTYPE),
    ],
)
def test_archive_boundaries(mod, tmp_path, name, kind):
    d, _ = mod
    path = tmp_path / "x.tar.gz"
    with tarfile.open(path, "w:gz") as f:
        t = tarfile.TarInfo(name)
        t.type = kind
        f.addfile(t, io.BytesIO())
    with pytest.raises(ValueError, match="Unexpected"):
        d.unpack(path, "rev")
