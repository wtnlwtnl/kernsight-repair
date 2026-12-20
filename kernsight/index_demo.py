"""Exercise a complete named repair on private in-memory SQLite databases.

Only the local demonstrations measure this controlled, synthetic workload.
The sampler knows neither the keys to repair nor the deployment marker.
"""

from __future__ import annotations

import random
import sqlite3
import time
from collections import defaultdict
from contextlib import ExitStack, closing

from . import experiment

STAGES = ("balances", "tax", "refunds", "returns")
LAYOUT = experiment.Layout(STAGES, (("order_index", STAGES[:2]), ("return_index", STAGES[2:4])))
FULL = frozenset(name for name, _ in LAYOUT.sites)
NONE = frozenset()
POLICIES = (NONE, frozenset(["order_index"]), frozenset(["return_index"]), FULL)
QUERIES = (
    "SELECT sum(cents) FROM orders WHERE account=?",
    "SELECT sum(cents * 19 / 100) FROM orders WHERE account=?",
    "SELECT sum(cents) FROM refunds WHERE store=?",
    "SELECT count(cents) FROM refunds WHERE store=?",
)


def records(n, modulus):
    return [(i % modulus, (i * 331 + 101) % 4093) for i in range(n)]


def by_key(source):
    groups = defaultdict(list)
    for k, v in source:
        groups[k].append(v)
    return groups


class Shop:
    def __init__(self, stack):
        base = stack.enter_context(closing(sqlite3.connect(":memory:")))
        orders = records(82000, 64)
        refunds = records(6400, 32)
        self.orders = by_key(orders)
        self.refunds = by_key(refunds)
        base.executescript("""
            CREATE TABLE orders(account INTEGER,cents INTEGER);
            CREATE TABLE refunds(store INTEGER,cents INTEGER);
        """)
        base.executemany("INSERT INTO orders VALUES(?,?)", orders)
        base.executemany("INSERT INTO refunds VALUES(?,?)", refunds)
        base.commit()
        self.copies = {}
        for edits in POLICIES:
            db = stack.enter_context(closing(sqlite3.connect(":memory:")))
            base.backup(db)
            if "order_index" in edits:
                db.execute("CREATE INDEX order_index ON orders(account, cents)")
            if "return_index" in edits:
                db.execute("CREATE INDEX return_index ON refunds(store, cents)")
            db.execute("PRAGMA query_only=ON")
            self.copies[edits] = db
        # The old release had ordinary single-column indexes. The two forward
        # remedies are covering indexes built on disposable copies.
        base.execute("CREATE INDEX old_orders ON orders(account)")
        base.execute("CREATE INDEX old_refunds ON refunds(store)")
        base.execute("PRAGMA query_only=ON")
        self.copies[None] = base
        self.live = None

    def query(self, edits, account, store):
        db = self.copies[edits]
        arguments = ((account,), (account,), (store,), (store,))
        times = []
        outputs = []
        for query, args in zip(QUERIES, arguments, strict=True):
            start = time.perf_counter_ns()
            value = db.execute(query, args).fetchone()[0]
            times.append(time.perf_counter_ns() - start)
            outputs.append(value)
        a = self.orders.get(account, [])
        b = self.refunds.get(store, [])
        expected = [
            sum(a) if a else None,
            sum(c * 19 // 100 for c in a) if a else None,
            sum(b) if b else None,
            len(b),
        ]
        return experiment.Measurement(tuple(times), outputs == expected)

    def checks(self, edits):
        cases = {"empty": (-1, 10000), "first": (0, 0), "last": (63, 31), "null": (None, None)}
        return {name: self.query(edits, *args).correct for name, args in cases.items()}

    def execute(self, ticket, edits):
        rng = random.Random(ticket)
        return self.query(edits, rng.randrange(64), rng.randrange(32))

    def history(self, seed, *, paired=False):
        for edits in self.copies:
            if not all(self.checks(edits).values()):
                raise ValueError("Schema check failed")
        source = random.Random(f"history/{seed}")
        for i in range(36):
            if i == 24:
                self.live = NONE
            ticket = source.getrandbits(50)
            if paired and i >= experiment.WARM:
                import secrets

                live = secrets.randbits(1)
                order = (self.live, None) if live == 0 else (None, self.live)
                a, b = (self.execute(ticket, mask) for mask in order)
                yield experiment.Pair(ticket, live, a, b)
                continue
            result = self.execute(ticket, self.live)
            if not result.correct:
                raise ValueError("Pre-intervention mismatch")
            yield result.durations_ns


def demo(
    *,
    seed=4409,
    goals=STAGES,
    prune=False,
    ordered=False,
    radius_bp=0,
    detector="two",
    priority_bp=None,
    skip_idle=False,
    immediate_release=False,
    opposite=False,
):
    """Switch a disposable local binding, validate it, and restore before exit."""
    if type(opposite) is not bool or opposite and detector not in experiment.REVERSALS:
        raise ValueError("Opposite-order evidence requires a reversal detector")
    if detector == "serial" and radius_bp:
        raise ValueError(
            "Choose --detector serial-range or serial-priority before asking for a positive radius"
        )
    if opposite and radius_bp:
        raise ValueError("Opposite-order claims apply only at the nominal limits")
    with ExitStack() as stack:
        shop = Shop(stack)
        receipt = experiment.run(
            LAYOUT,
            shop.history(seed, paired=detector in experiment.PAIRED),
            shop.execute,
            shop.checks,
            seed=seed,
            prune=prune,
            ordered=ordered,
            detector=detector,
            priority_bp=priority_bp,
            skip_idle=skip_idle,
            immediate_release=immediate_release,
            available=lambda: shop.live == NONE,
        )
        edits = experiment.recommend(receipt, goals, radius_bp=radius_bp, opposite=opposite)
        initial = shop.live
        outcome = "no_recommendation"
        try:
            if receipt["status"] == "monitor_rejected":
                outcome = "invalid_monitor"
            elif initial != NONE:
                # An early alarm consumes this demonstration. It cannot modify the old snapshot.
                outcome = "interrupted_before_change"
            elif edits:
                shop.live = frozenset(edits)
                fresh = shop.execute(f"post-check/{seed}", shop.live)
                outcome = (
                    "validated"
                    if fresh.correct and all(shop.checks(shop.live).values())
                    else "reverted"
                )
        finally:
            shop.live = initial
        return receipt, {
            "status": receipt["status"],
            "request": (receipt["alarm"] or {}).get("position"),
            "ranked": (receipt["alarm"] or {}).get("ranked", []),
            "decision_executions": receipt["observed"],
            "scope": receipt["scope"],
            "protected": list(goals),
            "radius_bp": radius_bp,
            "suggested_edits": list(edits or ()),
            "disposable_check": outcome,
            "binding_restored": shop.live == initial,
        }
