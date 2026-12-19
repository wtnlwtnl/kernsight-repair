"""Execute the SQLite index experiment on private replicas, or verify recorded observations."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import random
import sqlite3
import time
from dataclasses import asdict
from pathlib import Path

from package_data import obtain

from kernsight import catalog as db
from kernsight import pilot
from kernsight import range_dispatch as live
from kernsight.jobs import Observation, detect

HERE = Path(__file__).resolve().parent
SEED = 6135280
FULL = (0, *pilot.family(tuple(range(8))), 255)
PANEL = (-1, -2, -3, -4)
BATCH = 24
COUNT = 576


def version():
    files = (
        "catalog",
        "range_dispatch",
        "ranges",
        "jobs",
        "minimal",
        "contrast",
        "resources",
        "graded_dispatch",
        "grades",
        "pilot",
        "transaction",
        "verification",
    )
    digests = {}
    for f in [Path(__file__), *(HERE.parent / "kernsight" / (name + ".py") for name in files)]:
        digests[f.name] = hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    return digests


def schedule():
    generator = random.Random(SEED)
    raw = []
    for mode in db.SQL:
        for previous in range(256):
            for sham in [False, True] if previous % 8 == 0 else [False]:
                raw.append((mode, previous, sham))
    generator.shuffle(raw)
    for i, (mode, prior, sham) in enumerate(raw):
        yield {
            "index": i,
            "mode": mode,
            "old": prior,
            "sham": sham,
            "current": prior if sham else 255 - prior,
            "change": generator.randint(20, 28),
        }


def tickets(spec):
    groups = {}
    for label, count in (
        ("heat", 3),
        ("trace", spec["change"] + 12),
        ("live", 29),
        ("dense", 29),
        ("held", 100),
    ):
        groups[label] = [
            int.from_bytes(
                hashlib.sha256(f"{SEED}|{spec['index']}|{label}|{i}".encode()).digest()[:8], "big"
            )
            >> 1
            for i in range(count)
        ]
    return groups


def census():
    specs = list(schedule())
    ids = [t for s in specs for tokens in tickets(s).values() for t in tokens]
    if len(specs) != COUNT or len(ids) != len(set(ids)):
        raise ValueError("Missing episode or overlapping requests")
    return specs


def assigned(spec, mask):
    return spec["current"] ^ (mask & (spec["old"] ^ spec["current"]))


def metadata():
    return {
        "seed": SEED,
        "version": version(),
        "python": platform.python_version(),
        "os": platform.system(),
        "arch": platform.machine(),
        "database": db.SHA,
        "sqlite": sqlite3.sqlite_version,
        "cpus": sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
    }


def smoke(store):
    check = {}
    for name in db.SQL:
        regular = db.Request(store, name, 20261222057)
        panel = [db.Request(store, name, i, True) for i in range(4)]
        states = []
        for n in range(256):
            plan = store.plans(name, n, regular.keys)
            if len(plan) != 8 or any(x & n != x for x in plan):
                raise ValueError("Detected an uninstalled index")
            if not regular.read(n)[1]:
                raise ValueError("The SQL and Python answers disagree")
            states.append([r.read(n)[1] for r in panel])
        check[name] = states
    return check


def warm(store, spec, groups):
    log = []
    for t in groups["heat"]:
        if not db.Request(store, spec["mode"], t).read(spec["old"])[1]:
            raise ValueError("Invalid warmup")
    for i, t in enumerate(groups["trace"]):
        which = spec["old" if i < spec["change"] else "current"]
        elapsed, ok = db.Request(store, spec["mode"], t).read(which)
        if not ok:
            raise ValueError("Warm or installed result differs from oracle")
        log.append(Observation(elapsed, (1,) * 8))
    return log


def inspect_plans(store, spec, trace, groups):
    first = detect(trace, monitor_components=True)
    plans = []
    if first:
        for i in (first.index - 1, first.index):
            keys = store.oracle.request(groups["trace"][i])
            flags = (spec["old"], spec["current" if first.index >= spec["change"] else "old"])
            plans.append([list(store.plans(spec["mode"], m, keys)) for m in flags])
    return plans


class Backend:
    def __init__(self, store, spec):
        self.active = 0
        self.spec = spec
        self.store = store
        self.code = spec["current"]
        self.session = store.db(self.code)
        self.request = None

    def activate(self, mask):
        self.code = assigned(self.spec, mask)
        self.session = self.store.db(self.code)
        self.active = mask

    def measure(self, seed, edge):
        if self.request is None or self.request[0] != seed:
            self.request = (
                seed,
                db.Request(self.store, self.spec["mode"], -1 - seed if edge else seed, edge),
            )
        req = self.request[1]
        if self.session is not self.store.db(self.code):
            raise RuntimeError("Lost SQLite binding")
        elapsed, valid = req.read(self.code)
        if not self.active and not valid:
            raise ValueError("Current result differs from the independent reference")
        return elapsed, "ok" if valid else "difference"


def encode(row):
    return [
        row.token,
        list(row.order),
        [list(row.elapsed[m]) for m in row.order],
        [m for m in row.order if not row.valid[m]],
    ]


def order_for(t, domain):
    order = list(domain)
    random.Random(t ^ 0x4A63282E).shuffle(order)
    return order


def dense(store, spec, t, domain):
    req = db.Request(store, spec["mode"], t)
    order = order_for(t, domain)
    failures = []
    timings = []
    for arm in order:
        elapsed, correct = req.read(assigned(spec, arm))
        if not correct:
            if not arm:
                raise ValueError("Control answer disagrees with oracle")
            failures.append(arm)
        timings.append(list(elapsed))
    return [t, order, timings, failures]


def episode(spec, store):
    groups = tickets(spec)
    trace = warm(store, spec, groups)
    plans = inspect_plans(store, spec, trace, groups)
    alarm = db.diagnose(trace, plans)
    active = alarm.alarm is not None and alarm.alarm >= spec["change"]
    sparse = []
    reply = None
    session = Backend(store, spec)
    if active:
        reply = live.transact(
            session,
            0,
            int,
            alarm.target,
            alarm.orders["plan"][:3],
            groups["live"],
            PANEL,
            record=lambda edge, row: sparse.append([edge, encode(row)]),
        )
    if session.active != (reply.retained if reply else 0) or session.code != assigned(
        spec, session.active
    ):
        raise ValueError("Wrong final binding")
    final = [session.active, session.code]
    session.activate(0)
    other = [dense(store, spec, t, FULL[:-1]) for t in groups["dense"]] if active else []
    held = [dense(store, spec, t, FULL) for t in groups["held"]]
    return {
        "spec": spec,
        "trace": [list(t.durations) for t in trace],
        "plans": plans,
        "response": json.loads(json.dumps(asdict(reply))) if reply else None,
        "live": sparse,
        "final": final,
        "dense": other,
        "held": held,
    }


def decode(line):
    token, order, costs, fail = line
    if (
        len(fail) != len(set(fail))
        or not set(fail) <= set(order)
        or any(len(x) != 8 for x in costs)
        or any(k not in FULL for k in order)
    ):
        raise ValueError("Invalid trial record")
    return pilot.Block(
        token,
        tuple(order),
        {k: tuple(v) for k, v in zip(order, costs, strict=True)},
        {k: k not in fail for k in order},
    )


def parse(line, spec, store=None):
    if spec != line["spec"] or len(line["trace"]) != spec["change"] + 12:
        raise ValueError("Incomplete release")
    groups = tickets(spec)
    if any(len(r) != 8 or any(type(x) is not int or x <= 0 for x in r) for r in line["trace"]):
        raise ValueError("Wrong dimension or nonpositive time")
    trace = [Observation(tuple(r), (1,) * 8) for r in line["trace"]]
    if store is not None and inspect_plans(store, spec, trace, groups) != line["plans"]:
        raise ValueError("Different query plans")
    for before, after in line["plans"]:
        if any(m & spec["old"] != m for m in before):
            raise ValueError("Unknown previous index")
    alarm = db.diagnose(trace, line["plans"])
    active = alarm.alarm is not None and alarm.alarm >= spec["change"]
    reply = None
    if active:
        if any(m & spec["current"] != m for _, after in line["plans"] for m in after):
            raise ValueError("Unknown new index")

        def recorded():
            for edge, data in line["live"]:
                row = decode(data)
                expected = tuple(
                    sorted(
                        row.order,
                        key=lambda m: (random.Random(f"order:{row.token}:{m}").getrandbits(128), m),
                    )
                )
                if row.order != expected:
                    raise ValueError("Unplanned live block")
                yield edge, row

        reply = live.replay(
            alarm.orders["plan"][:3], alarm.target, groups["live"], PANEL, recorded()
        )
        if (
            json.loads(json.dumps(asdict(reply))) != line["response"]
            or sum(len(row[1]) for _, row in line["live"]) != reply.cost + reply.panel * 2
            or reply.cost > 73
        ):
            raise ValueError("Decision not reproducible")
    elif line["response"] is not None or line["live"] or line["dense"]:
        raise ValueError("Unexpected intervention")
    kept = reply.retained if active else 0
    if line["final"] != [kept, assigned(spec, kept)]:
        raise ValueError("Did not restore the expected replica")

    def complete(label, domain):
        result = []
        for token, value in zip(groups[label], line[label], strict=True):
            row = decode(value)
            if row.token != token or list(row.order) != order_for(token, domain):
                raise ValueError("Different assessment input or order")
            result.append(row)
        return result

    return alarm, reply, complete("dense", FULL[:-1]) if active else [], complete("held", FULL)


def chunk(out, i):
    return out / f"records-{i // BATCH:02}.jsonl.gz"


def save_chunk(path, rows):
    temp = path.with_suffix(".part")
    with (
        temp.open("wb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=5, mtime=0, filename="") as f,
    ):
        for x in rows:
            f.write((json.dumps(x, allow_nan=False, separators=(",", ":")) + "\n").encode())
    temp.replace(path)


def record(out, store, resume):
    specs = census()
    out.mkdir(parents=True, exist_ok=True)
    env = {**metadata(), "smoke": smoke(store)}
    info = out / "machine.json"
    if info.exists():
        if not resume or json.loads(info.read_text()) != env:
            raise ValueError("Supply a new output directory or resume an identical trial")
    else:
        with info.open("x") as f:
            json.dump(env, f, indent=2)
            f.write("\n")
    pending = out / "journal"
    pending.mkdir(exist_ok=True)
    started = time.perf_counter()
    batch = []
    for s in specs:
        i = s["index"]
        path = chunk(out, i)
        if path.exists():
            if not resume:
                raise FileExistsError(path)
            continue
        checkpoint = pending / f"{i:03}.json.gz"
        if checkpoint.exists():
            if not resume:
                raise FileExistsError(checkpoint)
            with gzip.open(checkpoint, "rt") as f:
                row = json.load(f)
        else:
            row = episode(s, store)
            save_chunk(checkpoint, [row])
        parse(row, s)
        batch.append(row)
        print(
            i + 1,
            len(specs),
            s["mode"],
            s["old"],
            s["sham"],
            round(time.perf_counter() - started, 1),
            flush=True,
        )
        if (i + 1) % BATCH == 0:
            if len(batch) != BATCH:
                raise ValueError("Invalid archive length")
            save_chunk(path, batch)
            batch.clear()


def stream(out, store=None):
    env = json.loads((out / "machine.json").read_text())
    if env["seed"] != SEED or env["version"] != version() or env["database"] != db.SHA:
        raise ValueError("Different measurement script or input")
    if store is not None and (
        env["smoke"] != smoke(store) or env["sqlite"] != sqlite3.sqlite_version
    ):
        raise ValueError("Different SQL reference or library")
    if any(
        len(env["smoke"][name]) != 256
        or any(
            len(group) != 4 or any(type(v) is not bool for v in group)
            for group in env["smoke"][name]
        )
        for name in db.SQL
    ):
        raise ValueError("Invalid boundary panel")
    specs = census()
    if set(out.glob("records-*.jsonl.gz")) != {chunk(out, s["index"]) for s in specs}:
        raise ValueError("Missing observations or incorrect number of files")
    for pos in range(0, COUNT, BATCH):
        with gzip.open(chunk(out, pos), "rt") as f:
            for line, spec in zip(f, specs[pos : pos + BATCH], strict=True):
                doc = json.loads(line)
                guard = {m: all(env["smoke"][spec["mode"]][assigned(spec, m)]) for m in FULL}
                yield spec, doc, guard, parse(doc, spec, store)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/catalog"))
    cli.add_argument("--data", type=Path, default=Path("data/retail"))
    cli.add_argument("--fetch", action="store_true")
    group = cli.add_mutually_exclusive_group()
    for name in ("smoke", "resume", "verify", "verify-source"):
        group.add_argument("--" + name, action="store_true")
    args = cli.parse_args()
    if args.verify:
        count = sum(1 for _ in stream(args.out))
    else:
        source = obtain(args.data / db.FILE, db.URL, db.SHA, args.fetch)
        with db.Store(source) as store:
            if args.smoke:
                print(metadata())
                print(
                    "4 checks x 256 schemas per mode",
                    {k: sum(map(all, v)) for k, v in smoke(store).items()},
                )
                return
            if not args.verify_source:
                record(args.out, store, args.resume)
            count = sum(1 for _ in stream(args.out, store))
    print("Reconstructed", count, "deployment decisions")


if __name__ == "__main__":
    main()
