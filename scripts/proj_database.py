"""Materialize lossless combinations of the PROJ 3629 schema fix or inspect one release.

This worker uses the standard library only. Its interpreter must link SQLite dynamically.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import shutil
import sqlite3
import struct
from pathlib import Path

VIEWS = (
    "coordinate_operation_view",
    "coordinate_operation_with_conversion_view",
    "crs_view",
    "object_view",
)
DEPENDENCIES = ((), (0,), (), (0, 2))
SCHEMA = "data/sql/proj_db_table_defs.sql"
NUMBERS = {"3400000": "3.40.0", "3410000": "3.41.0", "3410200": "3.41.2", "3420000": "3.42.0"}


def view_sql(source, name):
    matches = re.findall(rf"^CREATE VIEW {name} AS\b[^;]*;", source, flags=re.MULTILINE)
    if len(matches) != 1:
        raise ValueError(f"Expected one view {name}")
    return matches[0]


def variants(before, after):
    old = [view_sql(before, v) for v in VIEWS]
    new = [view_sql(after, v) for v in VIEWS]
    if any(a == b for a, b in zip(old, new, strict=True)):
        raise ValueError("Not all four sites changed")
    for key in range(16):
        text = before
        for j in range(4):
            if key & (1 << j):
                text = text.replace(old[j], new[j])
        if key == 15 and text != after:
            raise ValueError("Changes outside the four view definitions")
        yield key, [view_sql(text, v) for v in VIEWS]


def variant(root, key):
    return root / "bindings" / f"{key:02}"


def mkdb(root):
    original = root / "build/data/for_tests"
    old, new = (root / "parent.sql").read_text(), (root / "src" / SCHEMA).read_text()
    db = sqlite3.connect(f"file:{original}/proj.db?mode=ro", uri=True)
    for name in VIEWS:
        definition = db.execute("SELECT sql FROM sqlite_schema WHERE name=?", (name,)).fetchone()
        if definition != (view_sql(new, name).rstrip("; \n"),):
            raise ValueError(f"Source schema mismatch at {name}")
    db.close()
    for key, sql in variants(old, new):
        folder = variant(root, key)
        if folder.exists():
            raise FileExistsError(folder)
        temp = folder.with_suffix(".building")
        shutil.copytree(original, temp)
        db = sqlite3.connect(temp / "proj.db")
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                for name in VIEWS[::-1]:
                    db.execute("DROP VIEW " + name)
                for statement in sql:
                    db.execute(statement)
            if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError("Invalid database")
        finally:
            db.close()
        temp.rename(folder)


def fingerprint(cursor):
    """Keep types, lengths, multiplicities and column order, ignore order between rows."""
    names = [v[0] for v in cursor.description]
    hashes = []
    for row in cursor:
        value = hashlib.sha256()
        for x in row:
            if x is None:
                code, data = b"N", b""
            elif type(x) is int:
                code, data = b"I", struct.pack(">q", x)
            elif type(x) is float:
                code, data = b"F", struct.pack(">d", x)
            elif isinstance(x, str):
                code, data = b"T", x.encode("utf-8")
            elif isinstance(x, bytes):
                code, data = b"B", x
            else:
                raise TypeError(type(x))
            value.update(code + struct.pack(">Q", len(data)) + data)
        hashes.append(value.digest())
    return [names, len(hashes), hashlib.sha256(b"".join(sorted(hashes))).hexdigest()]


def plan(connection, name):
    text = "EXPLAIN QUERY PLAN SELECT * FROM " + name + " WHERE auth_name=? AND code=?"
    return [row[-1] for row in connection.execute(text, ("EPSG", "4326"))]


def review(root):
    docs = {}
    for key in range(16):
        path = variant(root, key) / "proj.db"
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            docs[str(key)] = {
                name: {
                    "plan": plan(db, name),
                    "rows": fingerprint(db.execute("SELECT * FROM " + name)),
                }
                for name in VIEWS
            }
        finally:
            db.close()
    return docs


def ranking(earlier, affected):
    def sources(lines):
        return {s.split()[1] for s in lines if s.startswith("SEARCH ")}

    all_lost = []
    for name in VIEWS:
        before = sources(earlier["0"][name]["plan"])
        after = sources(affected["0"][name]["plan"])
        all_lost.append(before - after)
    residual = [
        sorted(lost.difference(*(all_lost[j] for j in deps)))
        for lost, deps in zip(all_lost, DEPENDENCIES, strict=True)
    ]
    return residual, tuple(sorted(range(4), key=lambda i: -len(residual[i])))


def verify_engine(root, number):
    engine = root / f"sqlite-amalgamation-{number}" / "libsqlite3.so"
    maps = {
        Path(s.split()[-1]).resolve()
        for s in Path("/proc/self/maps").read_text().splitlines()
        if "/libsqlite3.so" in s
    }
    if maps != {engine.resolve()} or sqlite3.sqlite_version != NUMBERS[number]:
        raise RuntimeError("Worker requires dynamic linkage to the selected SQLite")
    return {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--number", choices=NUMBERS, required=True)
    cli.add_argument("--make", action="store_true")
    args = cli.parse_args()
    root = args.root.resolve()
    info = verify_engine(root, args.number)
    if args.make:
        if args.number != "3400000":
            raise ValueError("Use the reference engine to build the databases")
        mkdb(root)
    else:
        info["bindings"] = review(root)
    print(json.dumps(info, allow_nan=False))
