"""A checksum alone does not establish what a historical query returned."""

import importlib
import sqlite3
from pathlib import Path

import pytest

from kernsight.sql_checks import digest


@pytest.fixture
def mod(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("dbregress_examples")


def answer(rows):
    return {"exit": 0, "raw": {"rows": len(rows), "digest": digest(rows)}}


@pytest.mark.skipif(sqlite3.sqlite_version_info < (3, 42), reason="predates SQLite join2 fix")
def test_embedded_sqlite_agrees_with_both_references(mod):
    for v in mod.EXAMPLES.values():
        observations = {}
        for t in v.checks():
            db = sqlite3.connect(":memory:")
            try:
                db.executescript(t.setup)
                rows = db.execute(t.query).fetchall()
                assert (len(rows), digest(rows)) == (t.count, t.digest)
                observations[t.label] = answer(rows)
            finally:
                db.close()
        assert mod.infer(v, observations) == "1"


@pytest.mark.parametrize(
    "name,other",
    [("leftjoin-view-198b3e", "NULL"), ("minmax-b8ba2f", "2")],
)
def test_disagreement_requires_every_probe(mod, name, other):
    v = mod.EXAMPLES[name]
    observations = {
        "original": answer([(v.differing,)]),
        "is_one": answer([]),
        "is_other": answer([(1,)]),
    }
    assert mod.infer(v, observations) == other
    observations["is_one"] = answer([(1,)])
    assert mod.infer(v, observations) == "unresolved"
    observations["is_one"] = {"exit": 1}
    assert mod.infer(v, observations) == "unresolved"
    del observations["is_one"]
    with pytest.raises(ValueError, match="Incomplete"):
        mod.infer(v, observations)
