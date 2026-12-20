"""Checks of the finite answer generators, exact edit guards and suite inventory."""

import hashlib
import importlib
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from kernsight.sql_boundaries import probes
from kernsight.sql_checks import digest
from kernsight.sql_guards import GUARDS, LEFT, MINMAX


@pytest.mark.parametrize("name,n", [(LEFT, 216), (MINMAX, 320)])
def test_unique_checks(name, n):
    panel = list(probes(name))
    assert len(panel) == len({(q.group, q.label) for q in panel}) == n
    assert all(q.repeats == 1 for q in panel)
    assert len({q.query for q in panel}) >= 16


@pytest.mark.parametrize("name", [LEFT, MINMAX])
@pytest.mark.skipif(sqlite3.sqlite_version_info < (3, 47), reason="use a recent comparison build")
def test_integer_reference(name):
    for q in probes(name):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(q.setup)
            rows = db.execute(q.query).fetchall()
            assert (len(rows), digest(rows)) == (q.count, q.digest), q.label


@pytest.mark.parametrize("guard", list(GUARDS.values()))
def test_exact_location(guard):
    raw = b"test only\n" + guard.before + b"\n"
    with pytest.raises(ValueError):
        guard.apply(raw)
    fake = replace(guard, sha=hashlib.sha256(raw).hexdigest())
    assert fake.apply(raw) == b"test only\n" + guard.after + b"\n"
    assert fake.patch(raw).startswith("--- a/src/")
    with pytest.raises(ValueError):
        fake.apply(fake.apply(raw))
    repeated = replace(guard, sha=hashlib.sha256(raw * 2).hexdigest())
    with pytest.raises(ValueError):
        repeated.apply(raw * 2)


def module(monkeypatch, k):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("guarded_" + k)


def test_no_lookalike_files(tmp_path, monkeypatch):
    b = module(monkeypatch, "build")
    d = tmp_path / "test"
    d.mkdir()
    with pytest.raises(ValueError):
        b.tests(tmp_path, GUARDS[MINMAX])
    for name in (
        "minmax.test",
        "where9.test",
        "where.tcl",
        "jjoin.test",
        "join2.test",
        "outerjoin.test",
        "where.test.bak",
    ):
        (d / name).write_text("SQLite")
    assert set(b.tests(tmp_path, GUARDS[MINMAX])) == {"test/minmax.test", "test/where9.test"}
    assert set(b.tests(tmp_path, GUARDS[LEFT])) == {"test/join2.test", "test/outerjoin.test"}


def test_coverage_changes_count(monkeypatch, tmp_path):
    t = module(monkeypatch, "tests")
    monkeypatch.setattr(t, "stamp", lambda out: {})
    builds = {"one": {"candidate": {"inventory": {"a": ""}}}}

    def response(name):
        return {"code": 0, "stdout": name + "... Ok\n0 errors out of 2 tests\n", "stderr": ""}

    row = {
        "inputs": {},
        "script": "a",
        "answers": {"candidate": response("first"), "guard": response("second")},
    }
    raw = {"one": {"a": row}}
    assert t.audit(tmp_path, builds, raw)["one"]["outcomes"] == {"coverage-change": 1}
    del row["answers"]["guard"]
    with pytest.raises(ValueError):
        t.audit(tmp_path, builds, raw)
    with pytest.raises(ValueError):
        t.audit(tmp_path, builds, {"one": {}})


def test_unknown_case():
    with pytest.raises(ValueError):
        probes("other")
