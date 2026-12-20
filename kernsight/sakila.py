"""Read only numeric projections of the pinned example and time private replicas."""

from __future__ import annotations

import hashlib
import random
import re
import sqlite3
import time
from collections import defaultdict
from contextlib import closing
from pathlib import Path

FILE = "sakila_master.db"
URL = (
    "https://raw.githubusercontent.com/bradleygrant/sakila-sqlite3/"
    "9394b42d13888c3d3d3d56cd7e9c84fadafb71c7/" + FILE
)
SHA = "88c91a4a1a6b61f9d3f35904c0a173c887b25e73f20c3c2fdb073818c06f4268"
TABLES = (
    ("film_actor", ("actor_id", "film_id"), 2),
    ("film_category", ("film_id", "category_id"), 2),
    ("inventory", ("inventory_id", "film_id"), 1),
    ("rental", ("rental_id", "inventory_id", "customer_id"), 1),
    ("payment", ("payment_id", "customer_id", "rental_id"), 1),
)
SLOTS = (
    ("film_actor", "film_id"),
    ("film_category", "category_id"),
    ("inventory", "film_id"),
    ("rental", "inventory_id"),
    ("rental", "customer_id"),
    ("payment", "customer_id"),
)
NAMES = tuple("ks_" + t + "_" + k for t, k in SLOTS)
MARKER = re.compile(r"\bUSING (?:COVERING )?INDEX (ks_\w+)")
ALL = (1 << len(SLOTS)) - 1
SQL = (
    "SELECT count(*), coalesce(sum(actor_id),0) FROM film_actor WHERE film_id=?",
    (
        "SELECT count(*), coalesce(sum(i.inventory_id),0) FROM film_category c "
        "JOIN inventory i ON i.film_id=c.film_id WHERE c.category_id=?"
    ),
    (
        "SELECT count(*), coalesce(sum(r.customer_id),0) FROM inventory i "
        "JOIN rental r ON r.inventory_id=i.inventory_id WHERE i.film_id=?"
    ),
    "SELECT count(*), coalesce(sum(customer_id),0) FROM rental WHERE inventory_id=?",
    (
        "SELECT count(*), coalesce(sum(i.film_id),0) FROM rental r "
        "JOIN inventory i ON i.inventory_id=r.inventory_id WHERE r.customer_id=?"
    ),
    (
        "SELECT count(*), coalesce(sum(r.inventory_id),0) FROM payment p "
        "JOIN rental r ON r.rental_id=p.rental_id WHERE p.customer_id=?"
    ),
)


def source(path: Path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unrecognized Sakila file")
    result = {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        for name, cols, _ in TABLES:
            rows = list(db.execute(f"SELECT {','.join(cols)} FROM {name} ORDER BY rowid"))
            if not rows or any(v is not None and type(v) is not int for row in rows for v in row):
                raise ValueError("Numeric columns required")
            result[name] = rows
    return result


def build(data):
    with closing(sqlite3.connect(":memory:")) as con:
        for name, cols, primary in TABLES:
            fields = ",".join(k + " INTEGER" for k in cols)
            pk = ",".join(cols[:primary])
            con.execute(f"CREATE TABLE {name} ({fields},PRIMARY KEY ({pk}))")
            args = ",".join("?" for _ in cols)
            con.executemany(f"INSERT INTO {name} VALUES ({args})", data[name])
        con.commit()
        return con.serialize()


class Reference:
    """Construct weighted adjacencies independently of SQLite's join algorithms."""

    def __init__(self, data):
        film = dict(data["inventory"])
        copies = defaultdict(list)
        for inv, movie in data["inventory"]:
            copies[movie].append(inv)
        rental = {r: inv for r, inv, _ in data["rental"]}
        groups = [defaultdict(list) for _ in SQL]
        for actor, movie in data["film_actor"]:
            groups[0][movie].append(actor)
        for movie, category in data["film_category"]:
            groups[1][category].extend(copies[movie])
        for _, inv, customer in data["rental"]:
            if inv in film:
                groups[2][film[inv]].append(customer)
                groups[4][customer].append(film[inv])
            groups[3][inv].append(customer)
        for _, customer, lease in data["payment"]:
            if lease in rental:
                groups[5][customer].append(rental[lease])
        self.maps = tuple({k: (len(v), sum(v)) for k, v in g.items()} for g in groups)
        self.keys = []
        self.hot = []
        cols = {n: c for n, c, _ in TABLES}
        for i, (name, key) in enumerate(SLOTS):
            j = cols[name].index(key)
            domain = sorted({row[j] for row in data[name] if row[j] is not None})
            self.keys.append(domain)
            best = sorted(domain, key=lambda v: -self.maps[i].get(v, (0, 0))[0])
            self.hot.append(best[: (len(best) + 9) // 10])

    def inputs(self, ticket: int, hot: bool):
        if type(ticket) is not int or ticket < -4:
            raise ValueError("Invalid ticket")
        if ticket < 0:
            return tuple((None, -1, 0, domain[-1] + 1)[-ticket - 1] for domain in self.keys)
        generator = random.Random(ticket)
        return tuple(generator.choice(d) for d in (self.hot if hot else self.keys))

    def expected(self, keys):
        return tuple(m.get(key, (0, 0)) for m, key in zip(self.maps, keys, strict=True))


class Store:
    def __init__(self, path: Path):
        data = source(path)
        self.reference = Reference(data)
        self.projection = build(data)
        self.sessions = {}

    def db(self, flags: int):
        if type(flags) is not int or not 0 <= flags <= ALL:
            raise ValueError("Unknown schema")
        if flags not in self.sessions:
            con = sqlite3.connect(":memory:")
            try:
                con.deserialize(self.projection)
                con.execute("PRAGMA trusted_schema=OFF")
                con.execute("PRAGMA temp_store=MEMORY")
                for i, (table, key) in enumerate(SLOTS):
                    if flags & (1 << i):
                        con.execute(f"CREATE INDEX {NAMES[i]} ON {table} ({key})")
                con.execute("PRAGMA query_only=ON")
                names = {
                    row[0]
                    for row in con.execute("SELECT name FROM sqlite_master WHERE type='index'")
                }
                if flags != sum(1 << i for i, k in enumerate(NAMES) if k in names):
                    raise ValueError("Schema mismatch")
                self.sessions[flags] = con
            except BaseException:
                con.close()
                raise
        return self.sessions[flags]

    def __enter__(self):
        try:
            for state in range(ALL + 1):
                self.db(state)
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc):
        for db in self.sessions.values():
            db.close()
        self.sessions.clear()


class Request:
    def __init__(self, store, token, hot=False):
        keys = store.reference.inputs(token, hot)
        self.expected = store.reference.expected(keys)
        self.calls = tuple((sql, (k,)) for sql, k in zip(SQL, keys, strict=True))
        self.store = store

    def read(self, state):
        con = self.store.db(state)
        times = []
        answers = []
        for sql, args in self.calls:
            start = time.perf_counter_ns()
            row = con.execute(sql, args).fetchone()
            times.append(time.perf_counter_ns() - start)
            answers.append(row)
        if any(x <= 0 for x in times):
            raise ValueError("Nonpositive query time")
        return tuple(times), tuple(answers) == self.expected

    def plans(self, state):
        con = self.store.db(state)
        paths = []
        start = time.perf_counter_ns()
        for sql, args in self.calls:
            found = 0
            for row in con.execute("EXPLAIN QUERY PLAN " + sql, args):
                for name in MARKER.findall(row[3]):
                    found |= 1 << NAMES.index(name)
            paths.append(found)
        ns = time.perf_counter_ns() - start
        if any(m & state != m for m in paths) or ns <= 0:
            raise ValueError("Execution plan refers to unavailable index or timing invalid")
        return paths, ns
