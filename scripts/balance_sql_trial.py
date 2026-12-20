"""Fixed-workload comparison on actual Chinook queries. Read docs/balance-sql.md first."""

from __future__ import annotations

import argparse
import gc
import gzip
import hashlib
import json
import os
import platform
import random
import sqlite3
import statistics
import time
from fractions import Fraction
from itertools import combinations
from pathlib import Path

from kernsight import catalog as db

SEED = 614339
TARGET = 8_000_000
BATCH = 64
MAXIMUM = 4096
PHASES = ("pilot", "confirm", "held")
COUNTS = (3, 26, 32)
ROOT = Path("runs/balance-sql")
CALIBRATION = "calibration.json"
RECORDS = "records.jsonl.gz"
CODES = ("base", "benefit")
SKEW = ("balanced", "left", "right")


def stamps():
    return {
        f.name: hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for f in (Path(__file__), Path(db.__file__))
    }


def seed(pair, tag):
    return random.Random(f"balance/{SEED}/{pair}/{tag}")


def factors():
    for i, (a, b) in enumerate(combinations(range(8), 2)):
        remaining = [(b + x) % 8 for x in range(1, 8) if (b + x) % 8 != a]
        c, d = remaining[:2]
        mix = seed(i, "placement")
        order = list(range(3))
        mix.shuffle(order)
        fixed = {
            "pair": i,
            "columns": [a, b, c, d],
            "positions": order,
            "change": mix.randint(20, 28),
        }
        for bonus in (0, 30):
            for z in (0, 25, -25):
                yield fixed | {"bonus": bonus, "skew": z, "control": False}
        yield fixed | {"bonus": 30, "skew": 0, "control": True}


def number(x, flags, key):
    if x is None or x <= 0:
        flags.append(key + "-infeasible")
        return 1
    n = (x + Fraction(1, 2)) // 1
    if n > MAXIMUM:
        flags.append(key + "-capped")
    if not n:
        flags.append(key + "-floor")
    return max(1, min(n, MAXIMUM))


def size(spec, costs):
    """Compute each call count exactly from the independent integer calibration."""
    a, b, c, d = spec["columns"]
    extra = spec["bonus"]
    offset = spec["skew"]
    wanted = [45 + extra // 2 + offset, 45 + extra // 2 - offset, extra]
    flags = []
    calls = []
    for key, i, share in zip(("A", "B", "C"), (a, b, c), wanted, strict=True):
        if not share:
            calls.append(0)
            continue
        gap = costs[i][0] - costs[i][1]
        demand = Fraction(TARGET * share, 100) / gap if gap > 0 else None
        calls.append(number(demand, flags, key))
    remain = TARGET - sum(
        n * costs[i][j] for n, i, j in zip(calls, (a, b, c), (1, 1, 0), strict=True)
    )
    calls.append(number(remain / costs[d][0], flags, "D"))
    return {"calls": calls, "flags": flags}


def design(costs):
    rows = [r | size(r, costs) for r in factors()]
    seed(-1, "profile").shuffle(rows)
    return [s | {"index": i} for i, s in enumerate(rows)]


def schema(spec, mask):
    a, b, c, d = spec["columns"]
    if mask == -1 or spec["control"]:
        return db.ALL ^ (1 << c) ^ (1 << d)
    installed = db.ALL ^ (1 << a) ^ (1 << b) ^ (1 << d)
    return installed ^ sum(
        1 << spec["columns"][slot]
        for pos, slot in enumerate(spec["positions"])
        if mask & (1 << pos)
    )


def calendar(spec):
    """Matched tickets across profiles, with a separate random order per measured block."""
    order = seed(spec["index"], "executions")
    tag = spec["pair"] * 1000
    for t in range(3):
        yield "warm", tag + t, [-1]
    for t in range(spec["change"] + 12):
        yield "monitor", tag + 10 + t, [-1 if t < spec["change"] else 0]
    if spec["control"]:
        return
    for i in range(4):
        yield "guard", i, order.sample(range(7), 7)
    for j, (name, count) in enumerate(zip(PHASES, COUNTS, strict=True)):
        for t in range(count):
            yield name, tag + 100 * (j + 1) + t, order.sample(range(7), 7)


def events(oracle, column, count, token, edge=False):
    keys = oracle.keys[column]
    if edge:
        args = [(None, -1, 0, keys[-1] + 1)[token]]
    else:
        stream = seed(token, "parameter/" + str(column))
        args = stream.choices(keys, k=count)
    reference = oracle.answers["direct"][column]
    return [(db.SQL["direct"][column], (k,), reference.get(k, (0, 0))) for k in args]


def timed(conn, items):
    # Time query execution and reading the aggregate, not the dictionary oracle.
    if not items:
        raise ValueError("Empty measurement stage")
    before = gc.isenabled()
    gc.disable()
    try:
        start_cpu = time.thread_time_ns()
        start = time.perf_counter_ns()
        result = [conn.execute(sql, args).fetchone() for sql, args, _ in items]
        elapsed = time.perf_counter_ns() - start
        cpu = time.thread_time_ns() - start_cpu
    finally:
        if before:
            gc.enable()
    if min(cpu, elapsed) <= 0 or any(x != y[-1] for x, y in zip(result, items, strict=True)):
        raise ValueError("Clock or output mismatch")
    return [elapsed, cpu]


def setup_order():
    order = seed(-1, "calibration")
    for j in range(32):
        for i in order.sample(range(8), 8):
            yield i, j, order.sample(range(2), 2)


def calibrate(store):
    records = []
    for i, j, order in setup_order():
        xs = events(store.oracle, i, BATCH, -j - 1)
        measured = [timed(store.db(db.ALL if z else db.ALL ^ (1 << i)), xs) for z in order]
        records.append([i, j, order, measured])
    return records


def slot_cost(records):
    samples = [[[], []] for _ in range(8)]
    for item, expected in zip(records, setup_order(), strict=True):
        i, j, order, measured = item
        if (i, j, order) != expected:
            raise ValueError("Calibration setting changed")
        for z, pair in zip(order, measured, strict=True):
            if len(pair) != 2 or any(type(x) is not int or x <= 0 for x in pair):
                raise ValueError("Invalid calibration response")
            if j:
                samples[i][z].append(pair[0])
    return [[Fraction(statistics.median(v), BATCH) for v in t] for t in samples]


def once(store, spec):
    log = []
    for phase, t, order in calendar(spec):
        xs = [
            events(store.oracle, i, n, t, phase == "guard")
            for i, n in zip(spec["columns"], spec["calls"], strict=True)
        ]
        slots = [xs[0], xs[1], xs[2] + xs[3]]
        obs = []
        for arm in order:
            conn = store.db(schema(spec, arm))
            obs.append([timed(conn, slots[j]) for j in spec["positions"]])
        log.append([phase, t, order, obs])
    return {"spec": spec, "log": log}


def check_calibration(doc):
    if doc["code"] != stamps() or doc["file"] != db.SHA:
        raise ValueError("Different database or trial source")
    settings = design(slot_cost(doc["records"]))
    if doc["settings"] != settings:
        raise ValueError("Wrong calibration or conditions")
    return settings


def check_record(spec, item):
    if spec != item["spec"] or set(item) != {"spec", "log"}:
        raise ValueError("Changed case or order")
    for row, expected in zip(item["log"], calendar(spec), strict=True):
        name, t, order, data = row
        if (name, t, order) != expected or len(data) != len(order):
            raise ValueError("Unexpected assignment")
        for arm in data:
            if len(arm) != 3 or any(
                len(z) != 2 or any(type(n) is not int or n <= 0 for n in z) for z in arm
            ):
                raise ValueError("Missing observation")


def stream(out):
    settings = check_calibration(json.loads((out / CALIBRATION).read_text()))
    with gzip.open(out / RECORDS, "rt") as f:
        for spec, item in zip(settings, map(json.loads, f), strict=True):
            check_record(spec, item)
            yield item


def publish(out, settings):
    target = out / RECORDS
    if target.exists():
        raise FileExistsError(target)
    temp = out / "archive.tmp"
    with temp.open("wb") as g, gzip.GzipFile(filename="", fileobj=g, mode="wb", mtime=0) as f:
        for s in settings:
            data = (out / "observations" / str(s["index"])).read_bytes()
            check_record(s, json.loads(data))
            f.write(data + b"\n")
    temp.replace(target)


def run(out, source):
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) != 1:
        raise ValueError("Pin to one core")
    path = out / CALIBRATION
    if (out / RECORDS).exists():
        raise FileExistsError(out / RECORDS)
    info = {
        "python": platform.python_version(),
        "os": platform.system(),
        "arch": platform.machine(),
        "sqlite": sqlite3.sqlite_version,
        "cpu": cpus,
    }
    base = out / "observations"
    base.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    with db.Store(source / db.FILE) as store:
        if not path.exists():
            doc = {"code": stamps(), "file": db.SHA, "info": info, "records": calibrate(store)}
            doc["settings"] = design(slot_cost(doc["records"]))
            with path.open("x") as f:
                json.dump(doc, f, separators=(",", ":"))
                f.write("\n")
        doc = json.loads(path.read_text())
        settings = check_calibration(doc)
        if info != doc["info"]:
            raise ValueError("Changed host or software")
        for spec in settings:
            dest = base / str(spec["index"])
            if dest.exists():
                check_record(spec, json.loads(dest.read_text()))
                continue
            record = once(store, spec)
            check_record(spec, record)
            temp = base / "pending.tmp"
            temp.write_text(json.dumps(record, separators=(",", ":")))
            temp.replace(dest)
            print(
                spec["index"] + 1,
                "of",
                len(settings),
                spec["pair"],
                round(time.monotonic() - start, 1),
                flush=True,
            )
    publish(out, settings)
    print(sum(1 for _ in stream(out)), "complete settings")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", required=True, type=Path)
    cli.add_argument("--out", type=Path, default=ROOT)
    args = cli.parse_args()
    run(args.out, args.data)
