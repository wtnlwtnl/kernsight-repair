"""Eight fixed SQL templates and independent result functions for the DuckDB study.

Only the reviewed generated tables are supported. Never apply the rewrites to
unrelated applications. See docs/quantiles.md for scope and links to reports.
"""

from __future__ import annotations

import hashlib
import math
import random
from collections import Counter
from functools import lru_cache

TAGS = ("walk", "batch", "lateral", "keys", "bands", "scores", "sort", "parts")
DOMAIN = {
    "walk": (120_000, 195_000),  # origin vertex
    "batch": (100, 100_000),  # offset of the list of integers
    "lateral": (0, 4095),  # selected id
    "keys": (3600, 4096),  # number of seeds
    "bands": (4300, 5000),  # number of distinct blocks
    "scores": (420, 512),  # number of outer rows
    "sort": (2200, 2600),  # fanout rows
    "parts": (0, 8191),  # start of a fixed-width excerpt
}
EDGES = {
    "walk": (0, 1, 199999, 200000),
    "batch": (-444, -17, -5, 0),
    "lateral": (-1, 0, 4095, 4096),
    "keys": (0, 1, 100, 4096),
    "bands": (0, 1, 101, 5000),
    "scores": (0, 1, 120, 512),
    "sort": (0, 1, 128, 2600),
    "parts": (-8192, -8191, 16383, 16384),
}
CUTS = (98, 95, 92, 87, 80, 70, 60, 50, 40, 30)
DDL = (
    """CREATE TABLE graph_edges AS
       SELECT (i // 2)::INTEGER AS src,
              ((i * 1103515245 + 12345) % greatest(i // 2, 1))::INTEGER AS dst
       FROM range(400000) t(i) ORDER BY src""",
    "CREATE TABLE people AS SELECT i AS id FROM range(4096) t(i)",
    "CREATE VIEW nodes AS SELECT id, struct_pack(k := id) AS node FROM people",
    """CREATE TABLE seeds AS
       SELECT i, struct_pack(k := i%100, p := repeat('x',128)||i::VARCHAR) AS m
       FROM range(4096) t(i)""",
    """CREATE TABLE vectors AS
       SELECT j AS id, j%5000 AS block_id,
              CASE WHEN j%101 = 0 THEN NULL ELSE (j*7919+17)%512 END AS value_key,
              list_transform(range(64), lambda x:
                 ((((j*7919+17)%512)*(7+x)+31*x)%19+1)::FLOAT)::FLOAT[64] AS v
       FROM range(10000) t(j)""",
    "CREATE TABLE documents AS SELECT 'doc-'||i AS name, i AS id FROM range(512) t(i)",
    "CREATE TABLE names AS SELECT i AS docid, 'doc-'||i AS name FROM range(512) t(i)",
    "CREATE TABLE postings AS SELECT (i*19+23)%120 AS docid, 1+i%3 AS w FROM range(192) t(i)",
    "CREATE TABLE scale AS SELECT 2::BIGINT AS c",
    """CREATE TABLE packs AS SELECT i AS id,
       list_transform(range(96), lambda x: (13*i+7*x+3*i*x)%997) AS vals
       FROM range(128) t(i)""",
    "CREATE TABLE fan AS SELECT i AS seq, i%128 AS id FROM range(2600) t(i)",
    "CREATE TABLE pieces AS SELECT i, md5(i::VARCHAR) AS s FROM range(16384) t(i)",
)


def ticket(key, token):
    if key not in TAGS or type(token) is not int:
        raise ValueError("Expected a known query and integer ticket")
    if token < 0:
        if token < -4:
            raise ValueError("Unknown boundary case")
        return EDGES[key][-token - 1]
    return random.Random(f"{key}/{token}").randint(*DOMAIN[key])


def walk(start, edit):
    if not edit:
        return f"""WITH RECURSIVE paths(v,d) AS (
            SELECT {start}, 0 UNION
            SELECT g.dst,p.d+1 FROM paths p JOIN graph_edges g ON g.src=p.v WHERE p.d<5
            ) SELECT count(*) FROM paths"""
    levels = [f"s0 AS MATERIALIZED (SELECT {start} AS v)"]
    for d in range(1, 6):
        levels.append(
            f"s{d} AS MATERIALIZED (SELECT DISTINCT g.dst AS v "
            f"FROM s{d - 1} p JOIN graph_edges g ON g.src=p.v)"
        )
    total = "+".join(f"(SELECT count(*) FROM s{i})" for i in range(6))
    return "WITH " + ",\n".join(levels) + " SELECT " + total


def batch(start, edit):
    if not edit:
        return [f"SELECT ({v})::BIGINT + 2::BIGINT + 3::BIGINT" for v in range(start, start + 32)]
    values = ",".join(f"({i},{start + i})" for i in range(32))
    return [f"SELECT v::BIGINT + 2::BIGINT + 3::BIGINT FROM (VALUES {values}) t(i,v) ORDER BY i"]


def lateral(who, edit):
    inside = f"(SELECT * FROM nodes WHERE id={who})" if edit else "nodes"
    return f"""SELECT max(q.x) FROM nodes o, LATERAL (
        SELECT r.x FROM {inside} i, LATERAL (
            WITH RECURSIVE walk(x) AS (
              SELECT i.node.k UNION ALL SELECT x+1 FROM walk WHERE x<i.node.k+2
            ) SELECT x FROM walk
        ) r WHERE i.node.k=o.node.k
    ) q WHERE o.id={who}"""


def keys(n, edit):
    field = "m.k AS k" if edit else "m"
    inner = "s.k" if edit else "s.m.k"
    return f"""SELECT count(*),sum(w.k) FROM
        (SELECT {field} FROM seeds WHERE i<{n}) s, LATERAL (
        WITH RECURSIVE walk(k,d) AS (
        SELECT {inner},0 UNION ALL SELECT k+1,d+1 FROM walk WHERE d<2
        ) SELECT k FROM walk) w"""


def bands(n, edit):
    rel = f"vectors a JOIN vectors b ON a.block_id=b.block_id AND a.id<>b.id WHERE a.block_id<{n}"
    expr = "array_cosine_similarity(a.v,b.v)"
    guards = "WHEN a.value_key IS NULL OR b.value_key IS NULL THEN -1 WHEN a.value_key=b.value_key THEN 11"
    prefix = ""
    if edit:
        prefix = f"""WITH paired AS MATERIALIZED
           (SELECT a.value_key AS l, b.value_key AS r, {expr} AS score FROM {rel}) """
        expr = "score"
        rel = "paired"
        guards = "WHEN l IS NULL OR r IS NULL THEN -1 WHEN l=r THEN 11"
    options = " ".join(f"WHEN {expr}>={v / 100:.2f} THEN {10 - i}" for i, v in enumerate(CUTS))
    return (
        prefix
        + "SELECT band,count(*) FROM (SELECT CASE "
        + guards
        + " "
        + options
        + f" ELSE 0 END AS band FROM {rel}) t GROUP BY band ORDER BY band"
    )


def scores(n, edit):
    grouped = "SELECT docid,sum(w*(SELECT c FROM scale)) AS score FROM postings GROUP BY docid"
    if edit:
        return f"""WITH scored AS MATERIALIZED ({grouped})
            SELECT count(*),sum(score)
            FROM documents d JOIN names a ON a.name=d.name
            JOIN scored s ON s.docid=a.docid WHERE d.id<{n} AND score IS NOT NULL"""
    return f"""SELECT count(*),sum(score) FROM (
        SELECT name,(WITH scored AS ({grouped})
        SELECT score FROM scored s JOIN names a ON s.docid=a.docid
        WHERE a.name=documents.name) AS score FROM documents WHERE id<{n}
        ) t WHERE score IS NOT NULL"""


def sorting(n, edit):
    source = "SELECT id,list_sort(vals) AS numbers FROM packs"
    pre = f"WITH sorted AS MATERIALIZED ({source}) " if edit else ""
    table = "sorted" if edit else f"({source})"
    return pre + f"SELECT sum(numbers[1]) FROM {table} p JOIN fan f ON p.id=f.id WHERE f.seq<{n}"


def parts(start, edit):
    s = "s"
    for sep in "abcd":
        expr = f"len(string_split({s},'{sep}'))"
        if not edit:
            expr = f"CASE WHEN '{sep}' IS NOT NULL THEN {expr} END"
        s = f"CASE WHEN 0<{expr} THEN split_part({s},'{sep}',1) END"
    return f"SELECT max({s}) FROM pieces WHERE i>={start} AND i<{start + 8192}"


SINGLE = {
    "walk": walk,
    "lateral": lateral,
    "keys": keys,
    "bands": bands,
    "scores": scores,
    "sort": sorting,
    "parts": parts,
}


def statements(key, token, edit):
    if type(edit) is not bool:
        raise ValueError("Choose one of two template arms")
    v = ticket(key, token)
    return batch(v, edit) if key == "batch" else [SINGLE[key](v, edit)]


def cone(start):
    level, total = {start}, 1
    for _ in range(5):
        level = {
            (i * 1103515245 + 12345) % max(j, 1)
            for j in level
            if 0 <= j < 200000
            for i in (2 * j, 2 * j + 1)
        }
        total += len(level)
    return total


@lru_cache(maxsize=8192)
def category(i):
    if not i % 101 or not (i + 5000) % 101:
        return -1
    u, v = [(j * 7919 + 17) % 512 for j in (i, i + 5000)]
    if u == v:
        return 11
    a, b = [[(q * (7 + x) + 31 * x) % 19 + 1 for x in range(64)] for q in (u, v)]
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    scale = math.sqrt(sum(x * x for x in a) * sum(x * x for x in b))
    return next((10 - j for j, t in enumerate(CUTS) if 100 * dot >= t * scale), 0)


@lru_cache(maxsize=16384)
def prefix(i):
    s = hashlib.md5(str(i).encode("ascii"), usedforsecurity=False).hexdigest()
    return s[: min((s.find(c) for c in "abcd" if c in s), default=len(s))]


@lru_cache(maxsize=128)
def smallest(i):
    return min((13 * i + 7 * x + 3 * i * x) % 997 for x in range(96))


@lru_cache(maxsize=16384)
def expected(key, value):
    """Return ordered tuples of result fields using the generated inputs, without SQL."""
    if key == "walk":
        return ((cone(value),),)
    if key == "batch":
        return tuple((i + 5,) for i in range(value, value + 32))
    if key == "lateral":
        return ((value + 2 if 0 <= value < 4096 else None,),)
    if key == "keys":
        return ((value * 3, sum(3 * (i % 100 + 1) for i in range(value)) if value else None),)
    if key == "bands":
        z = Counter(category(i) for i in range(value))
        return tuple((band, count * 2) for band, count in sorted(z.items()))
    if key == "scores":
        rolls = [((i * 19 + 23) % 120, 2 * (1 + i % 3)) for i in range(192)]
        included = [(j, w) for j, w in rolls if j < value]
        return ((len({j for j, w in included}), sum(w for j, w in included) if included else None),)
    if key == "sort":
        return ((sum(smallest(i % 128) for i in range(value)) if value else None,),)
    if key == "parts":
        return (
            (
                max(
                    (prefix(i) for i in range(max(0, value), min(16384, value + 8192))),
                    default=None,
                ),
            ),
        )
    raise ValueError("Unknown query")


def oracle(key, token):
    return expected(key, ticket(key, token))
