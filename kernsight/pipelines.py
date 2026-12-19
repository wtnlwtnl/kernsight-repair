"""CPU-only jobs whose producer choice affects downstream work and behavior."""

from __future__ import annotations

import bisect
import json
import random
import sqlite3
import time
import zlib
from collections import Counter, defaultdict
from functools import partial

import numpy as np

FAMILIES = ("range", "orders", "json", "graph", "compressed", "tokens")
REGIMES = ("short", "long", "mixture")
SIZES = {
    "range": (2, 32),
    "orders": (2, 48),
    "json": (1, 9),
    "graph": (1, 32),
    "compressed": (1, 24),
    "tokens": (1, 32),
}


def request(family, regime, seed, edge=False):
    if family not in FAMILIES or regime not in REGIMES:
        raise ValueError("Unknown pipeline or workload")
    rng = random.Random(seed)
    long = regime == "long" or (regime == "mixture" and rng.random() < 0.5)
    q = SIZES[family][int(long)]
    if family == "range":
        values = rng.choices(range(0, 4096, 2), k=2048)
        asks = [tuple(sorted(rng.sample(range(1, 4096, 2), 2))) for _ in range(q)]
        if edge:
            values[0] = 1024
            asks[0] = (1019, 1024)
        return values, asks
    if family == "orders":
        return [(rng.randrange(160), rng.randrange(200)) for _ in range(2048)], rng.choices(
            range(160), k=q
        )
    if family == "json":
        names = tuple("abcdefghij")
        payload = [
            json.dumps({k: rng.randrange(1000) for k in names}, separators=(",", ":"))
            for _ in range(512)
        ]
        return payload, rng.sample(names, q)
    if family == "graph":
        edges = []
        for _ in range(2048):
            v = rng.randrange(256)
            edges.append((v, (v + rng.randrange(1, 256)) % 256))
        nodes = rng.choices(range(256), k=q)
        if edge:
            edges[0] = (nodes[0], nodes[0])
        return edges, nodes
    if family == "compressed":
        # A batch of repeated byte symbols. The platform's zlib sees the
        # identical uncompressed payload for every arm of a request.
        return bytes(rng.choices(range(32, 96), k=32768)), rng.choices(range(32768), k=q)
    words = rng.choices([f"Part-{i:04}" for i in range(120)], k=2048)
    terms = [f"part-{i:04}" for i in rng.choices(range(120), k=q)]
    if edge:
        words[0] = "Straße"
        terms[0] = "strasse"
    return words, terms


def produce(family, version, data):
    if family == "range":
        return (version, sorted(data) if version else tuple(data))
    if family == "orders":
        db = sqlite3.connect(":memory:")
        try:
            db.execute("CREATE TABLE orders(customer INTEGER, amount INTEGER)")
            db.executemany("INSERT INTO orders VALUES (?,?)", data)
            if version:
                db.execute("CREATE INDEX by_customer ON orders(customer)")
            db.commit()
        except BaseException:
            db.close()
            raise
        return db
    if family == "json":
        return (version, [json.loads(s) for s in data] if version else tuple(data))
    if family == "graph":
        if not version:
            return (False, tuple(data))
        adj = defaultdict(list)
        for i, j in data:
            if i != j:
                adj[i].append(j)
        return (True, adj)
    if family == "compressed":
        width = 2048 if version else len(data)
        return (width, [zlib.compress(data[k : k + width], 1) for k in range(0, len(data), width)])
    if family != "tokens":
        raise ValueError("Unknown producer")
    return (version, Counter(w.casefold() for w in data) if version else [w.lower() for w in data])


def consume(family, version, intermediate, queries):
    if family == "orders":
        db = intermediate
        if version:
            marks = ",".join("?" for _ in queries)
            # Only the count of bound parameters affects this SQL text.
            rows = db.execute(
                f"SELECT customer,sum(amount) FROM orders WHERE customer IN ({marks}) GROUP BY customer",
                queries,
            )
            totals = dict(rows)
            return tuple(totals.get(q, 0) for q in queries)
        return tuple(
            db.execute(
                "SELECT coalesce(sum(amount),0) FROM orders WHERE customer=?", (q,)
            ).fetchone()[0]
            for q in queries
        )
    indexed, x = intermediate
    if family == "range":
        if version:
            a = np.asarray(x)
            return tuple(int(((a >= lo) & (a <= hi)).sum()) for lo, hi in queries)
        if indexed:
            return tuple(
                bisect.bisect_left(x, hi) - bisect.bisect_left(x, lo) for lo, hi in queries
            )
        return tuple(sum(lo <= v < hi for v in x) for lo, hi in queries)
    if family == "json":
        if not version:
            return tuple(sum((r if indexed else json.loads(r))[k] for r in x) for k in queries)
        sums = dict.fromkeys(queries, 0)
        for row in x:
            rec = row if indexed else json.loads(row)
            for k in queries:
                sums[k] += rec[k]
        return tuple(sums[k] for k in queries)
    if family == "graph":
        if not version:
            if indexed:
                return tuple(tuple(x.get(q, ())) for q in queries)
            return tuple(tuple(j for i, j in x if i == q) for q in queries)
        if indexed:
            selected = {q: x.get(q, ()) for q in set(queries)}
        else:
            selected = {q: [] for q in set(queries)}
            for v, w in x:
                if v in selected:
                    selected[v].append(w)
        return tuple(tuple(selected[q]) for q in queries)
    if family == "compressed":
        width = indexed
        if not version:
            return tuple(zlib.decompress(x[i // width])[i % width] for i in queries)
        needed = {i // width for i in queries}
        decoded = {k: zlib.decompress(x[k]) for k in needed}
        return tuple(decoded[i // width][i % width] for i in queries)
    if family != "tokens":
        raise ValueError("Unknown consumer")
    if not version:
        return tuple(x[q] if indexed else x.count(q) for q in queries)
    counts = x if indexed else Counter(x)
    return tuple(counts[q] for q in queries)


def implementations(family, code):
    if family not in FAMILIES or code not in range(4):
        raise ValueError("Unknown release")
    return partial(produce, family, bool(code & 1)), partial(consume, family, bool(code & 2))


def execute(bindings, counts, data):
    if tuple(counts) != (1, 1):
        raise ValueError("One producer call and one consumer call per request")
    a, b = bindings
    payload, queries = data
    start = time.perf_counter_ns()
    temp = a(payload)
    middle = time.perf_counter_ns()
    try:
        result = b(temp, queries)
        stop = time.perf_counter_ns()
    finally:
        if isinstance(temp, sqlite3.Connection):
            temp.close()
    return (middle - start, stop - middle), result
