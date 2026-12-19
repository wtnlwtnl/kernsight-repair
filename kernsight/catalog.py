"""SQLite query reports for a private in-memory copy of the pinned Chinook example.

No user SQL, writable application databases, external plugins or migrations.
The timed query is checked against an independently built in-memory sum.
"""

from __future__ import annotations

import hashlib
import random
import re
import sqlite3
import time
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from .jobs import GATE, WARM, detect
from .minimal import Target

FILE = "Chinook_Sqlite.sqlite"
SHA = "7651ba378ac2fcd0dfc3c66fb101f7a7eed3ba39a612ec642b96e20702061f15"
URL = (
    "https://raw.githubusercontent.com/lerocha/chinook-database/"
    "7f67772503d71ba90f19283c38e93923addb43fa/ChinookDatabase/DataSources/" + FILE
)
SLOTS = (
    ("Album", "ArtistId"),
    ("Invoice", "CustomerId"),
    ("InvoiceLine", "InvoiceId"),
    ("InvoiceLine", "TrackId"),
    ("PlaylistTrack", "TrackId"),
    ("Track", "AlbumId"),
    ("Track", "GenreId"),
    ("Track", "MediaTypeId"),
)
INDEXES = tuple("IFK_" + table + key for table, key in SLOTS)
ALL = 255
MARKER = re.compile(r"\bUSING (?:COVERING )?INDEX (IFK_\w+)")
DIRECT = (
    "AlbumId",
    "InvoiceId",
    "Quantity",
    "Quantity",
    "PlaylistId",
    "Milliseconds",
    "Milliseconds",
    "Milliseconds",
)
JOINS = (
    ("Track", "AlbumId", "Milliseconds"),
    ("InvoiceLine", "InvoiceId", "Quantity"),
    ("Track", "TrackId", "Milliseconds"),
    ("Invoice", "InvoiceId", "CustomerId"),
    ("Playlist", "PlaylistId", "PlaylistId"),
    ("Album", "AlbumId", "ArtistId"),
    ("PlaylistTrack", "TrackId", "PlaylistId"),
    ("InvoiceLine", "TrackId", "Quantity"),
)


def query(i, joined):
    table, key = SLOTS[i]
    extra = ""
    field = "a." + DIRECT[i]
    if joined:
        second, link, measure = JOINS[i]
        extra = f" JOIN {second} b ON b.{link}=a.{link}"
        field = "b." + measure
    return f"SELECT COUNT(*),COALESCE(SUM({field}),0) FROM {table} a{extra} WHERE a.{key}=?"


SQL = {mode: tuple(query(i, mode == "joined") for i in range(8)) for mode in ("direct", "joined")}


class Oracle:
    """A relational join implemented from flat rows, with no use of SQLite aggregations."""

    def __init__(self, conn):
        fields = {
            "Album": ("ArtistId", "AlbumId"),
            "Invoice": ("CustomerId", "InvoiceId"),
            "InvoiceLine": ("InvoiceId", "TrackId", "Quantity"),
            "Track": ("TrackId", "AlbumId", "GenreId", "MediaTypeId", "Milliseconds"),
            "PlaylistTrack": ("TrackId", "PlaylistId"),
            "Playlist": ("PlaylistId",),
        }
        rows = {
            k: [
                dict(zip(v, row, strict=True))
                for row in conn.execute(f"SELECT {','.join(v)} FROM {k}")
            ]
            for k, v in fields.items()
        }
        self.answers = {name: [] for name in SQL}
        self.keys = []
        for i, (table, key) in enumerate(SLOTS):
            second, link, measure = JOINS[i]
            by_key = defaultdict(list)
            for other in rows[second]:
                if other[link] is not None:
                    by_key[other[link]].append(other[measure])
            solo = defaultdict(list)
            joined = defaultdict(list)
            for row in rows[table]:
                if row[key] is not None:
                    solo[row[key]].append(row[DIRECT[i]])
                    joined[row[key]].extend(by_key.get(row[link], ()))
            self.keys.append(tuple(sorted(solo)))
            for mode, x in (("direct", solo), ("joined", joined)):
                self.answers[mode].append({k: (len(z), sum(z)) for k, z in x.items()})

    def request(self, seed, edge=False):
        if edge:
            return tuple((None, -1, 0, items[-1] + 1)[seed] for items in self.keys)
        rng = random.Random(seed)
        return tuple(rng.choice(keys) for keys in self.keys)

    def expected(self, mode, keys):
        return tuple(
            values.get(k, (0, 0)) for values, k in zip(self.answers[mode], keys, strict=True)
        )


def plan(conn, mode, keys):
    paths = []
    for sql, key in zip(SQL[mode], keys, strict=True):
        details = conn.execute("EXPLAIN QUERY PLAN " + sql, (key,)).fetchall()
        if not details or any(len(row) != 4 for row in details):
            raise ValueError("Unrecognized SQLite plan")
        names = {name for row in details for name in MARKER.findall(row[-1])}
        paths.append(sum(1 << i for i, label in enumerate(INDEXES) if label in names))
    return tuple(paths)


class Store:
    def __init__(self, source):
        self.image = source.read_bytes()
        if hashlib.sha256(self.image).hexdigest() != SHA:
            raise ValueError("Unrecognized source. No database opened.")
        self.sessions = {}
        self.oracle = Oracle(self.db(ALL))

    def db(self, flags):
        if type(flags) is not int or not 0 <= flags <= ALL:
            raise ValueError("Invalid index configuration")
        if flags not in self.sessions:
            service = sqlite3.connect(":memory:")
            try:
                service.deserialize(self.image)
                service.execute("PRAGMA trusted_schema=OFF")
                service.execute("PRAGMA temp_store=MEMORY")
                for i, label in enumerate(INDEXES):
                    if not flags & (1 << i):
                        service.execute('DROP INDEX "' + label + '"')
                service.execute("PRAGMA query_only=ON")
                observed = {
                    r[0]
                    for r in service.execute("SELECT name FROM sqlite_master WHERE type='index'")
                }
                if flags != sum(1 << i for i, k in enumerate(INDEXES) if k in observed):
                    raise ValueError("Schema does not match requested index set")
                self.sessions[flags] = service
            except BaseException:
                service.close()
                raise
        return self.sessions[flags]

    def __enter__(self):
        try:
            for code in range(256):
                self.db(code)
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *exc):
        for handle in self.sessions.values():
            handle.close()
        self.sessions.clear()

    def plans(self, mode, flag, keys):
        return plan(self.db(flag), mode, keys)


class Request:
    def __init__(self, store, mode, token, edge=False):
        self.store = store
        self.keys = store.oracle.request(token, edge)
        self.expected = store.oracle.expected(mode, self.keys)
        self.queries = tuple((sql, (key,)) for sql, key in zip(SQL[mode], self.keys, strict=True))

    def read(self, flags):
        conn = self.store.db(flags)
        times = []
        results = []
        for sql, args in self.queries:
            start = time.perf_counter_ns()
            values = conn.execute(sql, args).fetchone()
            elapsed = time.perf_counter_ns() - start
            times.append(elapsed)
            results.append(values)
        if any(t <= 0 for t in times):
            raise ValueError("Nonpositive query time")
        return tuple(times), tuple(results) == self.expected


@dataclass(frozen=True)
class Diagnosis:
    alarm: int | None
    limits: tuple
    orders: dict

    @property
    def target(self):
        return Target(self.limits, self.orders["plan"][:2], local=False)


def diagnose(trace, plans):
    """Use only the warm calls and two causal observations at the first alarm."""
    first = detect(trace, monitor_components=True)
    expected = np.median([x.durations for x in trace[:WARM]], axis=0)
    caps = tuple((1.5 * expected).tolist())
    ids = tuple(range(8))
    if not first:
        if plans:
            raise ValueError("No plan inspection without an alarm")
        return Diagnosis(None, caps, dict.fromkeys(("plan", "time", "static", "order"), ids))
    if len(plans) != 2 or first.limits != caps or any(x.calls != (1,) * 8 for x in trace):
        raise ValueError("Incorrect query trace")
    window = np.array([o.durations for o in trace[first.index - 1 : first.index + 1]], float)
    total = window.sum(1)
    gap = np.maximum(GATE.gain * total, total - sum(caps))
    projected = ((window - expected) / gap[:, None]).min(axis=0)
    prior = tuple(sorted(ids, key=lambda i: -projected[i]))
    if prior != first.order["projection"]:
        raise ValueError("Ranking mismatch")
    weighted = [0.0] * 8
    lost = [0] * 8
    for pair in plans:
        if len(pair) != 2 or any(
            len(v) != 8 or any(type(i) is not int or i < 0 or i > 255 for i in v) for v in pair
        ):
            raise ValueError("Unexpected execution plan")
        old, current = pair
        for j in ids:
            missing = old[j] & ~current[j]
            for i in ids:
                if missing & (1 << i):
                    weighted[i] += max(0.0, float(projected[j]))
                    lost[i] += 1
    orders = {
        "order": ids,
        "time": prior,
        "static": tuple(sorted(ids, key=lambda i: -lost[i])),
        "plan": tuple(sorted(ids, key=lambda i: (-weighted[i], -projected[i]))),
    }
    return Diagnosis(first.index, caps, orders)
