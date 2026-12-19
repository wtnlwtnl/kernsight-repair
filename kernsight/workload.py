"""A process-private order export service for live, reversible experiments.

No production connector, no arbitrary commands. An edit toggles exactly one
predefined implementation. Each invocation returns the decoded logical result.
"""

from __future__ import annotations

import base64
import difflib
import json
import random
import re
import sqlite3
import time
import zlib
from dataclasses import dataclass

try:
    import resource
except ImportError:  # Windows
    resource = None

STAGES = ("catalog", "render", "codec")
ACTIONS = {
    "catalog": ("catalog.key", "catalog.top"),
    "render": ("render.json", "render.space"),
    "codec": ("codec.pack", "codec.deflate"),
}
RELEASE = frozenset(x for v in ACTIONS.values() for x in v)
PREVIOUS = frozenset()
NROWS = 24000


@dataclass(frozen=True)
class Request:
    account: int
    key: str | None = None
    top: int = 0
    records: tuple = ()
    text: str = ""
    payload: bytes = b""
    archive: bytes = b""
    report_rows: int = 0
    batch: int = 64


@dataclass(frozen=True)
class Measurement:
    elapsed: int
    catalog: int
    render: int
    codec: int
    thread_cpu: int
    minor_faults: int | None
    voluntary_switches: int | None
    involuntary_switches: int | None

    def features(self):
        return [self.elapsed, self.catalog, self.render, self.codec, self.thread_cpu]


def make_request(
    paths: tuple[str, ...], seed: int, size: float = 1.0, edge=False, load=False
) -> Request:
    """Generate inputs before the timer. Paths select request fields, never edits."""
    rng = random.Random(seed)
    size *= rng.uniform(0.92, 1.08)
    account = rng.randrange(1, NROWS + 1)
    parts = {}
    for name in paths:
        if name == "catalog.key":
            parts["key"] = str(account).zfill(9) if edge else str(account)
        elif name == "catalog.top":
            parts["top"] = rng.randint(12, 30)
        elif name == "render.json":
            parts["records"] = tuple(
                {"id": i, "value": rng.randint(1000, 9000), "active": bool(i % 2)}
                for i in range(int(450 * size))
            )
        elif name == "render.space":
            body = "\t order  001\npaid  shipment " + str(account) + " "
            if edge:
                body = body.replace("order ", "order\u00a0")
            parts["text"] = body * int(1800 * size)
        elif name == "codec.pack":
            parts["payload"] = rng.randbytes(int(112000 * size))
        elif name == "codec.deflate":
            # Semi-structured records with long-range repeated tokens.
            parts["archive"] = b"".join(
                b'{"order":%d,"region":%d,"status":%d,"total":%d}\n'
                % (i, rng.randrange(8), rng.randrange(6), rng.randrange(100000))
                for i in range(int(1350 * size))
            )
        else:
            raise ValueError(f"Unknown route {name}")
    return Request(
        account,
        report_rows=rng.randint(18000, NROWS) if load else 0,
        batch=rng.randint(80, 120),
        **parts,
    )


def rollback_edit(config: frozenset[str], action: str) -> frozenset[str]:
    if not config <= RELEASE or action not in RELEASE or action not in config:
        raise ValueError("Unknown or inapplicable edit")
    return config - {action}


def config_text(config: frozenset[str]) -> str:
    return (
        json.dumps(
            {k: ("revised" if k in config else "previous") for k in sorted(RELEASE)},
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )


def patch(before: frozenset[str], after: frozenset[str]) -> str:
    return "".join(
        difflib.unified_diff(
            config_text(before).splitlines(True),
            config_text(after).splitlines(True),
            fromfile="a/release.json",
            tofile="b/release.json",
        )
    )


class ExportService:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript("""
        CREATE TABLE items(id INTEGER PRIMARY KEY, amount INTEGER, status TEXT);
        CREATE INDEX priority ON items(amount DESC,id ASC);
        """)
        self.db.executemany(
            "INSERT INTO items VALUES(?,?,?)",
            ((i, (i * 7717) % 503, "paid" if i % 3 else "new") for i in range(1, NROWS + 1)),
        )
        self.db.commit()
        self.db.execute("PRAGMA query_only=ON")
        self.config = PREVIOUS

    def close(self):
        self.db.close()

    def catalog(self, q, config):
        base = self.db.execute(
            "SELECT amount,status FROM items WHERE id>=? LIMIT ?", (q.account % 23000, q.batch)
        ).fetchall()
        key = top = demand = None
        if q.key is not None:
            sql = (
                "SELECT amount FROM items WHERE CAST(id AS TEXT)=?"
                if "catalog.key" in config
                else "SELECT amount FROM items WHERE id=?"
            )
            key = self.db.execute(sql, (q.key,)).fetchone()
        if q.top:
            sql = (
                "SELECT id FROM items ORDER BY (amount+0) DESC,id LIMIT ?"
                if "catalog.top" in config
                else "SELECT id FROM items ORDER BY amount DESC,id LIMIT ?"
            )
            top = self.db.execute(sql, (q.top,)).fetchall()
        if q.report_rows:
            demand = self.db.execute(
                "SELECT status,sum(amount) FROM items WHERE id<=? GROUP BY status", (q.report_rows,)
            ).fetchall()
        return base, key, top, demand

    @staticmethod
    def render(q, config):
        result = squashed = None
        if q.records:
            if "render.json" in config:
                result = json.loads(json.dumps(q.records, sort_keys=True, indent=2))
            else:
                result = json.loads(json.dumps(q.records, separators=(",", ":")))
        if q.text:
            squashed = (
                re.sub(r"[ \t\r\n]+", " ", q.text).strip()
                if "render.space" in config
                else " ".join(q.text.split())
            )
        return result, squashed

    @staticmethod
    def codec(q, config):
        encoded = decoded = None
        if q.payload:
            if "codec.pack" in config:
                encoded = b"".join(
                    base64.b64encode(q.payload[i : i + 48]) for i in range(0, len(q.payload), 48)
                )
            else:
                encoded = base64.b64encode(q.payload)
        if q.archive:
            packet = zlib.compress(q.archive, 9 if "codec.deflate" in config else 1)
            decoded = zlib.decompress(packet)
        return encoded, decoded

    def measure(self, q: Request, config: frozenset[str] | None = None):
        state = self.config if config is None else config
        if not state <= RELEASE:
            raise ValueError("Unrecognized release setting")
        if resource is not None:
            before = resource.getrusage(resource.RUSAGE_SELF)
        wall = time.perf_counter_ns
        cpu0 = time.thread_time_ns()
        start = wall()
        a = self.catalog(q, state)
        t1 = wall()
        b = self.render(q, state)
        t2 = wall()
        c = self.codec(q, state)
        t3 = wall()
        cpu = time.thread_time_ns() - cpu0
        if resource is not None:
            after = resource.getrusage(resource.RUSAGE_SELF)
            counters = (
                after.ru_minflt - before.ru_minflt,
                after.ru_nvcsw - before.ru_nvcsw,
                after.ru_nivcsw - before.ru_nivcsw,
            )
        else:
            counters = (None, None, None)
        timing = Measurement(t3 - start, t1 - start, t2 - t1, t3 - t2, cpu, *counters)
        return timing, (a, b, c)

    def guarded_commit(self, expected, action, verify):
        """Compare and swap within this private instance. Any check failure rolls back."""
        if self.config != expected:
            raise RuntimeError("Stale configuration, refusing to overwrite")
        self.config = rollback_edit(expected, action)
        keep = False
        try:
            keep = bool(verify())
            return keep
        finally:
            if not keep:
                self.config = expected
