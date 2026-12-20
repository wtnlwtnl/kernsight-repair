"""Record unexecuted SQLite EXPLAIN QUERY PLAN trees in pinned private schemas."""

from __future__ import annotations

import argparse
import gzip
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from kernsight import catalog, sakila

SOURCES = {"direct": catalog, "joined": catalog, "paths": sakila}


def inspect(store, name):
    source = SOURCES[name]
    workload = source.SQL if name == "paths" else source.SQL[name]
    if name == "paths":
        inputs = [store.reference.inputs(t, False) for t in (0, 1, -1, -2, -3, -4)]
    else:
        inputs = [store.oracle.request(t) for t in (0, 1)] + [
            store.oracle.request(t, True) for t in range(4)
        ]
    table = []
    variable = []
    for state in range(source.ALL + 1):
        db = store.db(state)
        shapes = []
        for index, (sql, values) in enumerate(
            zip(workload, zip(*inputs, strict=True), strict=True)
        ):
            alternatives = []
            for key in values:
                output = db.execute("EXPLAIN QUERY PLAN " + sql, (key,)).fetchall()
                if not output or not all(len(x) == 4 for x in output):
                    raise ValueError("Unknown SQLite format")
                alternatives.append([list(r) for r in output])
            shapes.append(alternatives[0])
            for k, other in enumerate(alternatives[1:], 1):
                if other != alternatives[0]:
                    variable.append([state, index, k, other])
        table.append(shapes)
    return {"plans": table, "changes": variable, "keys": len(inputs), "database": source.SHA}


def materialize(chinook, paths):
    if sys.version_info < (3, 11):
        raise RuntimeError("Use Python 3.11 or newer for SQLite deserialize")
    with catalog.Store(chinook) as x:
        a, b = [inspect(x, mode) for mode in ("direct", "joined")]
    with sakila.Store(paths) as x:
        c = inspect(x, "paths")
    return {"version": sqlite3.sqlite_version, "modes": {"direct": a, "joined": b, "paths": c}}


def signature(rows):
    return tuple(tuple(v) for v in rows)


def subset(labels, name):
    db = SOURCES[name]
    names = db.NAMES if name == "paths" else db.INDEXES
    use = {s for a, b, c, text in labels for s in db.MARKER.findall(text)}
    return sum(1 << names.index(k) for k in use)


def validate(root, record):
    counts = Counter()
    keys = record["modes"]
    if set(keys) != set(SOURCES):
        raise ValueError("Incomplete modes")
    for mode, db in SOURCES.items():
        a = keys[mode]
        source = root / ("paths" if mode == "paths" else "catalog")
        old = json.loads((source / "machine.json").read_text())
        if (
            record["version"] != old["sqlite"]
            or db.SHA != a["database"]
            or db.SHA != old["database"]
        ):
            raise ValueError("Changed archive")
        if len(a["plans"]) != db.ALL + 1 or a["keys"] != 6:
            raise ValueError("Wrong schemas or keys")
        counts["bindings"] += len(a["changes"])
        for state, t in enumerate(a["plans"]):
            if len(t) != len(db.SLOTS):
                raise ValueError("Wrong query count")
            counts["schemas_by_mode"] += 1
            counts["primary"] += len(t)
            counts["all_explain"] += len(t) * a["keys"]
            for raw in t:
                if (
                    not raw
                    or any(
                        type(r[0]) is not int
                        or type(r[1]) is not int
                        or type(r[2]) is not int
                        or not isinstance(r[3], str)
                        for r in raw
                    )
                    or subset(raw, mode) & ~state
                ):
                    raise ValueError("Bad plan")
    return counts


def read(root, out):
    with gzip.open(out / "shapes.json.gz", "rt") as f:
        data = json.load(f)
    return data, validate(root, data)


def run(root, out, chinook, paths, verify):
    if (chinook is None) != (paths is None):
        raise ValueError("Supply both databases")
    if chinook:
        data = materialize(chinook, paths)
        print(validate(root, data))
        if verify:
            if read(root, out)[0] != data:
                raise ValueError("New plans differ")
        else:
            out.mkdir(exist_ok=True, parents=True)
            with (out / "shapes.json.gz").open("xb") as f:
                f.write(
                    gzip.compress(
                        json.dumps(data, sort_keys=True, separators=(",", ":")).encode(), mtime=0
                    )
                )
    elif verify:
        print(read(root, out)[1])
    else:
        raise ValueError("Supply database paths or --verify")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/plan-pilot"))
    cli.add_argument("--chinook", type=Path)
    cli.add_argument("--sakila", type=Path)
    cli.add_argument("--verify", action="store_true")
    arg = cli.parse_args()
    run(arg.root, arg.out, arg.chinook, arg.sakila, arg.verify)
