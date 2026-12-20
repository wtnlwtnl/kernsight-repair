"""Check query rows independently before comparing any aggregate fingerprints."""

from __future__ import annotations

import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import pytest

from kernsight import sql_checks as sc


@pytest.mark.parametrize("layout", list(sc.LAYOUTS))
@pytest.mark.parametrize(
    "needs_join2",
    [
        False,
        pytest.param(
            True,
            marks=pytest.mark.skipif(
                sqlite3.sqlite_version_info < (3, 42), reason="predates SQLite join2 fix"
            ),
        ),
    ],
)
def test_sql_matches_reference(layout, needs_join2):
    facts, tags = sc.tables()
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(sc.statements(facts, tags, layout))
        selected = [
            (group, name, query, reference)
            for group, name, query, reference in sc.queries(facts, tags)
            if (group == "outer" and name in {"3_absent", "99_absent"}) == needs_join2
        ]
        assert len(selected) == (2 if needs_join2 else 31)
        for group, name, query, reference in selected:
            assert db.execute(query).fetchall() == reference, (group, name)
    assert len(list(sc.sql_checks())) == 132


def test_inserts_match_printed_summary():
    tests = list(sc.inserts())
    assert len(tests) == 16
    for t in tests:
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(t.setup)
            db.executemany(t.query, [("UsrRow_", 1, 8.5, "ExampleText_")] * t.repeats)
            row = db.execute(
                "SELECT count(*),sum(Column2),sum(Column3),sum(UsrRowID='UsrRow_' "
                "AND Column4='ExampleText_') FROM t"
            ).fetchone()
            assert ":".join(str(int(x)) for x in row) == t.digest


def test_measurement_bytes():
    assert sc.digest([]) == "cbf29ce484222325"
    assert sc.digest([(1, None)]) != sc.digest([(1, 0)])
    assert sc.digest([(1, 2)]) != sc.digest([(1,), (2,)])
    assert sc.digest([(1,), (-1,)]) != sc.digest([(-1,), (1,)])
    with pytest.raises(TypeError):
        sc.digest([(1.0,)])


def test_inconclusive_is_not_a_veto(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import dbregress_behavior as driver

    t = next(sc.sql_checks())

    def answer(check):
        return {"exit": 0, "raw": {"rows": t.count, "digest": check}}

    rows = {
        "candidate": answer(t.digest),
        "1": answer("wrong"),
        "2": {"exit": 1},
        "3": {"exit": None},
    }
    buckets = {k: {"exceptions": [], "veto": [], "status": Counter()} for k in rows}
    driver.record(buckets, t, rows)
    assert buckets["1"]["veto"] == [[t.group, t.label]]
    assert buckets["2"]["status"]["error"] == 1 and not buckets["2"]["veto"]
    assert buckets["3"]["status"]["timeout"] == 1 and not buckets["3"]["veto"]
    driver.record(buckets, t, {**rows, "candidate": answer("wrong")})
    assert len(buckets["1"]["veto"]) == 1
    assert not driver.suite("sqlite_size_hint_driver.c")


def test_scope_uses_both_raw_and_normalized_inputs(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import dbregress_scope as audit

    record = {
        "plan.c": [["a", "functionA"], ["b", "functionB"], ["h", "functionC"]],
        "notes.h": [["x", "same"], ["y", "same"], ["y", "same"]],
    }
    assert audit.classify(record) == {
        "raw": ["plan.c", "notes.h"],
        "after_cpp": ["plan.c"],
        "reverted_cpp": ["plan.c"],
        "comment_only": ["notes.h"],
    }
    assert audit.equal(None, None, 0)
    assert not audit.equal(None, ["y", "same"], 0)
