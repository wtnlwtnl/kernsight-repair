"""Independent integer/NULL expectations for two directed, finite query panels."""

from __future__ import annotations

from itertools import product

from .sql_checks import Check, digest
from .sql_guards import LEFT, MINMAX


def _values(rows):
    return ",".join(
        "(" + ",".join("NULL" if v is None else str(v) for v in row) + ")" for row in rows
    )


def _probe(group, label, setup, query, result):
    return Check(group, label, setup, query, 1, len(result), digest(result))


def aggregates():
    """The maximum and minimum need not be in the first matching key or loop."""
    layouts = {
        "heap": "",
        "forward": "CREATE INDEX ix ON f(g,v);",
        "reverse": "CREATE INDEX ix ON f(g DESC,v DESC);",
        "mixed": "CREATE INDEX ix ON f(g ASC,v DESC); ANALYZE;",
        "value_first": "CREATE INDEX ix ON f(v,g);",
    }
    groups = (1, 2, 3, 4, 5)
    # The eligible group subset can be empty, singleton or noncontiguous.
    dimensions = ((1, 10), (2, 10), (3, 11), (4, 12))
    fixtures = {
        "unique": ((1, 6), (2, -5), (3, 9), (4, -2), (5, 0)),
        "ties": ((1, 4), (1, -5), (2, None), (3, 7), (4, 7), (4, -5)),
        "unseen": ((None, 3), (1, None), (2, None), (5, -8), (5, 12)),
        "sparse": ((None, 7), (2, 9), (2, 7), (2, -2), (4, None), (4, 0)),
    }
    for (layout, ddl), (name, facts) in product(layouts.items(), fixtures.items()):
        setup = (
            "CREATE TABLE f(g INT,v INT);CREATE TABLE d(g INTEGER PRIMARY KEY,k INT);"
            f"INSERT INTO f VALUES{_values(facts)};INSERT INTO d VALUES{_values(dimensions)};{ddl}"
        )
        # Use SQL inner joins and a missing-side test, plus forced outer-loop
        # order. Each last tuple describes the accepted keys independently.
        shapes = [
            ("all", "f", {None, *groups}),
            ("two", "f WHERE f.g IN (3,1)", {1, 3}),
            ("several", "f WHERE f.g IN (1,NULL,2,2,4)", {1, 2, 4}),
            ("empty", "f WHERE f.g IN (9,10)", set()),
            ("subquery", "f WHERE f.g IN (SELECT g FROM d WHERE k=10)", {1, 2}),
            ("join", "f JOIN d ON f.g=d.g WHERE d.k IN (10,11)", {1, 2, 3}),
            ("outer", "d CROSS JOIN f WHERE f.g=d.g AND d.k<>10", {3, 4}),
            ("unmatched", "f LEFT JOIN d ON f.g=d.g WHERE d.g IS NULL", {None, 5}),
        ]
        for label, clause, keys in shapes:
            values = [v for g, v in facts if g in keys and v is not None]
            for agg in (min, max):
                sql = f"SELECT {agg.__name__}(f.v) FROM {clause};"
                yield _probe(
                    "plans",
                    f"{layout}/{name}/{label}/{agg.__name__}",
                    setup,
                    sql,
                    [(agg(values, default=None),)],
                )


def projections():
    """Check which cursor owns a projected rowid in the presence of null extension."""
    tables = {
        "complete": ((1, 2), (2, 1), (4, 6)),
        "nullable": ((1, None), (2, 2), (3, None), (4, -3)),
        "gap": ((1, 1), (4, 2)),
    }
    outer = ((1, 2), (3, 4), (5, None))
    # A missing match supplies NULL for any projected value, including
    # constants and references to the outer query. Count, non-null count
    # and sum with a sentinel make null-extension differences visible.
    for (name, rows), filtered in product(tables.items(), (False, True)):
        setup = (
            "CREATE TABLE t(i INTEGER PRIMARY KEY,v INT);"
            "CREATE TABLE u(i INTEGER PRIMARY KEY,v INT);"
            f"INSERT INTO t VALUES{_values(outer)};INSERT INTO u VALUES{_values(rows)};"
            "CREATE INDEX extra ON u(v);"
        )
        filt = " WHERE b.i%2=0" if filtered else ""
        inner = [r for r in rows if not filtered or r[0] % 2 == 0]
        for label, expr, evaluate in [
            ("rowid", "b.rowid", lambda a, b, t: b[0]),
            ("local_id", "b.i", lambda a, b, t: b[0]),
            ("local_v", "b.v", lambda a, b, t: b[1]),
            ("local_add", "b.i+7", lambda a, b, t: b[0] + 7),
            ("constant", "19", lambda a, b, t: 19),
            ("outer_id", "t.i", lambda a, b, t: t[0]),
            ("outer_v", "t.v", lambda a, b, t: t[1]),
            ("outer_add", "t.i+11", lambda a, b, t: t[0] + 11),
            ("coalesce", "coalesce(b.v,t.v)", lambda a, b, t: b[1] if b[1] is not None else t[1]),
        ]:
            for kind, on, matched in [
                ("same", "q.key=a.i", lambda a, b, z: b[0] == a[0]),
                ("shift", "q.key=a.i+1", lambda a, b, z: b[0] == a[0] + 1),
                ("all_lost", "q.z=57", lambda a, b, z: z == 57),
                ("by_value", "q.z=a.i", lambda a, b, z: z == a[0]),
            ]:
                body = (
                    f"FROM u a LEFT JOIN (SELECT b.i AS key,{expr} AS z FROM u b{filt}) q ON {on}"
                )
                parts = [
                    f"(SELECT {agg} {body})"
                    for agg in ("count(*)", "count(q.z)", "sum(coalesce(q.z,-101))")
                ]
                query = "SELECT t.i," + ",".join(parts) + " FROM t ORDER BY t.i;"
                expected = []
                for t in outer:
                    zs = []
                    for a in rows:
                        vals = [
                            evaluate(a, b, t) for b in inner if matched(a, b, evaluate(a, b, t))
                        ]
                        zs.extend(vals if vals else [None])
                    expected.append(
                        (
                            t[0],
                            len(zs),
                            sum(z is not None for z in zs),
                            sum(z if z is not None else -101 for z in zs),
                        )
                    )
                yield _probe(
                    "cursors", f"{name}/{int(filtered)}/{label}/{kind}", setup, query, expected
                )


def probes(case):
    if case == LEFT:
        return projections()
    if case == MINMAX:
        return aggregates()
    raise ValueError("Not a directed case")
