"""Small, deterministic SQL result checks with a separate integer/null reference."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import NamedTuple

LAYOUTS = {
    "heap": "",
    "ascending": "CREATE INDEX ordered ON fact(g, v);",
    "descending": "CREATE INDEX ordered ON fact(g DESC, v DESC);",
    "statistics": "CREATE INDEX ordered ON fact(g, v); CREATE INDEX ix ON tags(g); ANALYZE;",
}


class Fact(NamedTuple):
    i: int
    g: int | None
    v: int | None


class Tag(NamedTuple):
    i: int
    g: int | None


@dataclass(frozen=True)
class Check:
    group: str
    label: str
    setup: str
    query: str
    repeats: int
    count: int
    digest: str


def digest(rows):
    """Reference driver's typed, row-ordered FNV-1a checksum for integers and NULL."""
    value = 14695981039346656037
    for row in rows:
        chunks = [b"R"]
        for x in row:
            if x is None:
                chunks.append(b"5:0:")
            elif type(x) is int:
                text = str(x)
                chunks.append(f"1:{len(text)}:{text}".encode("ascii"))
            else:
                raise TypeError("Only integer and NULL results are specified")
        for chunk in chunks:
            for byte in chunk:
                value = ((value ^ byte) * 1099511628211) % (1 << 64)
    return f"{value:016x}"


def tables():
    facts = []
    for i in range(1, 74):
        g = None if i % 11 == 0 else (3 * i + 1) % 7
        v = None if g == 5 or i % 13 == 0 else ((17 * i + 2 * i * i) % 41) - 20
        facts.append(Fact(i, g, v))
    tags = [Tag(i, k) for i, k in enumerate((3, 4, 1, 8, 3, 0, None, 6, 2, 5, None, 9, -1), 1)]
    return facts, tags


def statements(facts, tags, layout):
    def inserts(table, rows):
        for row in rows:
            values = ",".join("NULL" if x is None else str(x) for x in row)
            yield f"INSERT INTO {table} VALUES({values});"

    return "\n".join(
        [
            "CREATE TABLE fact(id INTEGER PRIMARY KEY, g INT, v INT);",
            "CREATE TABLE tags(id INTEGER PRIMARY KEY, g INT);",
            "CREATE TABLE unit(s INT); INSERT INTO unit VALUES(1);",
            *inserts("fact", reversed(facts)),
            *inserts("tags", tags),
            "CREATE VIEW projected AS SELECT id,g,v,COALESCE(v,17) AS known,42 AS code FROM fact;",
            LAYOUTS[layout],
        ]
    )


def queries(facts, tags):
    joined = [(a, b) for a, b in product(facts, tags) if a.g is not None and a.g == b.g]
    for key, predicate, take in [
        ("all", "1", lambda a, b: True),
        ("range", "f.v BETWEEN -6 AND 9", lambda a, b: a.v is not None and -6 <= a.v <= 9),
        ("either", "(f.v<0 OR t.id=2)", lambda a, b: b.i == 2 or (a.v is not None and a.v < 0)),
        ("same_group", "t.g=3 AND f.id>14", lambda a, b: b.g == 3 and a.i > 14),
    ]:
        sql = f"SELECT count(*) FROM tags t JOIN fact f ON f.g=t.g WHERE {predicate};"
        yield "join", key, sql, [(sum(take(a, b) for a, b in joined),)]
    groups = [
        ("mixed", "1,3", {1, 3}),
        ("reversed", "3,1", {1, 3}),
        ("nil", "5", {5}),
        ("missing", "99", {99}),
        ("null", "0,NULL,4", {0, 4}),
        ("repeated", "6,4,4,1", {1, 4, 6}),
        (
            "subquery",
            "SELECT g FROM tags WHERE id>=6",
            {b.g for b in tags if b.i >= 6 and b.g is not None},
        ),
    ]
    for name, op in (("min", min), ("max", max)):
        for key, clause, values in groups:
            sql = f"SELECT {name}(v) FROM fact WHERE g IN ({clause});"
            ans = op((a.v for a in facts if a.g in values and a.v is not None), default=None)
            yield "extreme", f"{name}_{key}", sql, [(ans,)]
    outer = []
    for tag in tags:
        held = [r for r in facts if tag.g is not None and r.g == tag.g]
        if not held:
            outer.append((tag.i, None, None, None, None))
        for r in held:
            outer.append((tag.i, r.i, r.v, 17 if r.v is None else r.v, 42))
    yield (
        "outer",
        "view",
        (
            "SELECT t.id,p.id,p.v,p.known,p.code FROM tags t LEFT JOIN projected p "
            "ON t.g=p.g ORDER BY t.id,p.id;"
        ),
        outer,
    )
    for key in (3, 99):
        for pred, suffix in (("z IS NOT NULL", "present"), ("z IS NULL", "absent"), ("z", "true")):
            sql = (
                "SELECT t.id,(SELECT 1 FROM unit u LEFT JOIN "
                f"(SELECT t.g AS z FROM unit v) q ON z={key} WHERE {pred}) "
                "FROM tags t ORDER BY t.id;"
            )
            expected = []
            for tag in tags:
                match = tag.g == key
                # Matched key is always nonzero. Otherwise all right fields are NULL.
                keep = not match if suffix == "absent" else match
                expected.append((tag.i, 1 if keep else None))
            yield "outer", f"{key}_{suffix}", sql, expected
    for direction, skip in product(("ASC", "DESC"), (0, 5, 17, 100)):
        desc = direction == "DESC"

        def sort_key(r, desc=desc):
            return (
                (r.v is None) if desc else (r.v is not None),
                (-1 if desc else 1) * (r.v or 0),
                r.i,
            )

        items = sorted((f for f in facts if f.g in (1, 3, 5)), key=sort_key)[skip : skip + 7]
        yield (
            "limited",
            f"{direction}_{skip}",
            f"SELECT id,v FROM fact WHERE g IN (1,3,5) ORDER BY v {direction},id ASC LIMIT 7 OFFSET {skip};",
            [(r.i, r.v) for r in items],
        )


def sql_checks():
    facts, tags = tables()
    for layout in LAYOUTS:
        setup = statements(facts, tags, layout)
        for family, label, query, rows in queries(facts, tags):
            yield Check(family, f"{layout}/{label}", setup, query, 1, len(rows), digest(rows))


def inserts():
    initial = (
        "CREATE TABLE t(UsrRowID TEXT,Column2 INTEGER,Column3 REAL,Column4 TEXT);"
        "CREATE INDEX amounts ON t(Column2,Column3);"
    )
    keep = "INSERT INTO t VALUES('seed',-2,4.0,'retained');"
    discard = "INSERT INTO t VALUES('seed',999,333.0,'removed');"
    prelude = [
        ("empty", "", 0),
        ("seed", keep, 1),
        ("committed", f"BEGIN;{keep}{keep}COMMIT;", 2),
        ("partial", f"BEGIN;{keep}SAVEPOINT s;{discard}ROLLBACK TO s;RELEASE s;COMMIT;", 1),
    ]
    for (name, setup, m), n, batch in product(prelude, (256, 1024), (False, True)):
        sql = ("-- single transaction\n" if batch else "") + "INSERT INTO t VALUES(?1,?2,?3,?4);"
        result = f"{n + m}:{n - 2 * m}:{17 * n // 2 + 4 * m}:{n}"
        yield Check("insert", f"{name}/{n}/{int(batch)}", initial + setup, sql, n, 1, result)
