"""Record or replay a plan-sensitive monitor and interventions over four-edit deployments."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import itertools
import json
import random
import sqlite3
import time
from dataclasses import asdict
from pathlib import Path

import catalog_trial as ct
from package_data import obtain

from kernsight import pilot, range_dispatch
from kernsight import sakila as db
from kernsight.access_paths import Paths
from kernsight.jobs import Observation
from kernsight.monitor import calibration

SEED = 24819371
COUNT = 1152
CAL = 256
BATCH = ct.BATCH
PANEL = ct.PANEL
CHANGES = tuple(itertools.combinations(range(6), 4))


def version():
    files = [
        Path(__file__),
        *(
            ct.HERE.parent / "kernsight" / (f + ".py")
            for f in ("sakila", "access_paths", "monitor")
        ),
    ]
    return {
        **ct.version(),
        **{
            p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for p in files
        },
    }


def episodes():
    rng = random.Random(SEED)
    cases = []
    for base in range(64):
        cases.extend((base, edit, False, False) for edit in CHANGES)
        cases.extend(
            (base, rng.choice(CHANGES), hot, sham)
            for hot, sham in [(True, False), (False, True), (True, True)]
        )
    rng.shuffle(cases)
    for i, (base, edit, hot, sham) in enumerate(cases):
        mask = sum(1 << j for j in edit)
        yield {
            "index": i,
            "old": base,
            "current": base if sham else base ^ mask,
            "edit": list(edit),
            "hot": hot,
            "sham": sham,
            "change": rng.randint(20, 28),
        }


def in_control():
    labels = list(range(64)) * 4
    random.Random(SEED + 1).shuffle(labels)
    for i, state in enumerate(labels):
        yield {"index": -1 - i, "old": state, "current": state, "hot": False, "change": 28}


def tickets(spec):
    labels = {"heat": 3, "trace": spec["change"] + 12}
    if spec["index"] >= 0:
        labels.update(live=29, dense=29, held=64, restricted=64)
    return {
        name: [
            int.from_bytes(
                hashlib.sha256(f"{SEED}|{spec['index']}|{name}|{i}".encode()).digest()[:8], "big"
            )
            >> 1
            for i in range(count)
        ]
        for name, count in labels.items()
    }


def census():
    cases = list(episodes())
    control = list(in_control())
    ids = [x for s in cases + control for tokens in tickets(s).values() for x in tokens]
    if len(cases) != COUNT or len(control) != CAL or len(ids) != len(set(ids)):
        raise ValueError("Missing episode or duplicated ticket")
    return cases, control


def smoke(store):
    flags = []
    for s in range(64):
        for hot in (False, True):
            req = db.Request(store, 945110, hot)
            req.plans(s)
            if not req.read(s)[1]:
                raise ValueError("Unexpected example result")
        flags.append([db.Request(store, t).read(s)[1] for t in PANEL])
    return flags


def trace(store, s, groups):
    for t in groups["heat"]:
        if not db.Request(store, t).read(s["old"])[1]:
            raise ValueError("Wrong warmup answer")
    calls = []
    for i, t in enumerate(groups["trace"]):
        after = i >= s["change"]
        req = db.Request(store, t, after and s["hot"])
        state = s["current" if after else "old"]
        elapsed, ok = req.read(state)
        if not ok:
            raise ValueError("Wrong answer on monitored request")
        paths, ns = req.plans(state)
        calls.append([list(elapsed), paths, ns])
    return calls


def monitor(s, groups, calls, store=None):
    history = []
    plans = []
    for i, (t, (cost, masks, ns)) in enumerate(zip(groups["trace"], calls, strict=True)):
        after = i >= s["change"]
        state = s["current" if after else "old"]
        if (
            len(cost) != 6
            or any(m & state != m for m in masks)
            or any(type(v) is not int or v < 1 for v in [ns, *cost])
        ):
            raise ValueError("Wrong plan or timings")
        if store is not None:
            req = db.Request(store, t, after and s["hot"])
            if req.plans(state)[0] != masks:
                raise ValueError("Access path mismatch")
        history.append(Observation(tuple(cost), (1,) * 6))
        plans.append(masks)
    return Paths(history, plans)


class Binding:
    def __init__(self, store, spec):
        self.store = store
        self.spec = spec
        self.last = None
        self.activate(0)

    def activate(self, mask):
        self.state = ct.assigned(self.spec, mask)
        self.session = self.store.db(self.state)
        self.active = mask

    def measure(self, seed, edge):
        if edge != (seed in PANEL):
            raise ValueError("Incorrect edge input")
        if self.last != seed:
            self.req = db.Request(self.store, seed, self.spec["hot"])
            self.last = seed
        if self.session is not self.store.db(self.state):
            raise RuntimeError("Binding mismatch")
        elapsed, valid = self.req.read(self.state)
        if not self.active and not valid:
            raise ValueError("Control query failed")
        return elapsed, "ok" if valid else "difference"


def dense(store, s, t, domain):
    request = db.Request(store, t, s["hot"])
    order = ct.order_for(t, domain)
    costs, fails = [], []
    for m in order:
        elapsed, valid = request.read(ct.assigned(s, m))
        if not valid:
            if not m:
                raise ValueError("Control result disagrees with reference")
            fails.append(m)
        costs.append(list(elapsed))
    return [t, order, costs, fails]


def domain(s):
    return (0, *pilot.family(s["edit"], 4))


def episode(store, s):
    groups = tickets(s)
    calls = trace(store, s, groups)
    chart = monitor(s, groups, calls)
    at = chart.first()
    session = Binding(store, s)
    sparse = []
    answer = None
    if at is not None and at >= s["change"]:
        plan = chart.propose(at, s["edit"])
        result = range_dispatch.transact(
            session,
            0,
            int,
            plan.target,
            plan.orders["plan"][:3],
            groups["live"],
            PANEL,
            record=lambda edge, row: sparse.append([edge, ct.encode(row)]),
        )
        if result.retained != session.active:
            raise ValueError("Wrong binding after decision")
        answer = json.loads(json.dumps(asdict(result)))
    final = [session.active, session.state]
    session.activate(0)
    full = domain(s)
    selected = (0, *pilot.subsets(final[0])) if final[0] else ()
    return {
        "spec": s,
        "trace": calls,
        "answer": answer,
        "live": sparse,
        "final": final,
        "dense": [dense(store, s, t, full) for t in groups["dense"]],
        "held": [dense(store, s, t, full) for t in groups["held"]],
        "restricted": [dense(store, s, t, selected) for t in groups["restricted"]]
        if selected
        else [],
    }


def decode(line, domain):
    token, order, times, failed = line
    if (
        len(failed) != len(set(failed))
        or not set(failed) <= set(order)
        or not set(order) <= set(domain)
        or any(len(v) != 6 for v in times)
    ):
        raise ValueError("Unexpected binding or timing dimension")
    return pilot.Block(
        token,
        tuple(order),
        {m: tuple(x) for m, x in zip(order, times, strict=True)},
        {m: m not in failed for m in order},
    )


def replay(s, record, store=None):
    if s != record["spec"]:
        raise ValueError("Wrong deployment")
    groups = tickets(s)
    full = domain(s)
    chart = monitor(s, groups, record["trace"], store)
    at = chart.first()
    result = None
    if at is not None and at >= s["change"]:

        def recorded():
            for edge, line in record["live"]:
                row = decode(line, full)
                order = sorted(
                    row.order,
                    key=lambda m: (random.Random(f"order:{row.token}:{m}").getrandbits(128), m),
                )
                if row.order != tuple(order):
                    raise ValueError("Wrong live execution order")
                yield edge, row

        plan = chart.propose(at, s["edit"])
        result = range_dispatch.replay(
            plan.orders["plan"][:3], plan.target, groups["live"], PANEL, recorded()
        )
        if (
            json.loads(json.dumps(asdict(result))) != record["answer"]
            or result.cost > 73
            or sum(len(line[1]) for _, line in record["live"]) != result.cost + 2 * result.panel
        ):
            raise ValueError("Trial failed to replay")
    elif record["answer"] is not None or record["live"]:
        raise ValueError("Unexpected live trial")
    kept = result.retained if result else 0
    if record["final"] != [kept, ct.assigned(s, kept)]:
        raise ValueError("Wrong observed final binding")

    def complete(label, bindings):
        rows = []
        for t, line in zip(groups[label] if bindings else [], record[label], strict=True):
            row = decode(line, bindings)
            if row.token != t or list(row.order) != ct.order_for(t, bindings):
                raise ValueError("Unplanned dense execution")
            rows.append(row)
        return rows

    selected = (0, *pilot.subsets(kept)) if kept else ()
    return (
        chart,
        result,
        complete("dense", full),
        complete("held", full),
        complete("restricted", selected),
    )


def threshold(lines, control, store=None):
    streams = []
    for line, s in zip(lines, control, strict=True):
        if s != line["spec"]:
            raise ValueError("Wrong calibration stream")
        streams.append(monitor(s, tickets(s), line["trace"], store).stream)
    return calibration(streams, 95)["combined"]["cusum"]


def calibration_rows(path, specs, store=None):
    with gzip.open(path, "rt") as f:
        return threshold((json.loads(line) for line in f), specs, store)


def record(out, store, resume):
    cases, control = census()
    out.mkdir(parents=True, exist_ok=True)
    env = {
        **ct.metadata(),
        "database": db.SHA,
        "seed": SEED,
        "version": version(),
        "smoke": smoke(store),
    }
    machine = out / "machine.json"
    if machine.exists():
        if not resume or json.loads(machine.read_text()) != env:
            raise ValueError("Use a new directory or resume an identical study")
    else:
        with machine.open("x") as f:
            json.dump(env, f, indent=2)
            f.write("\n")
    started = time.perf_counter()
    calibration_file = out / "in-control.jsonl.gz"
    if not calibration_file.exists():
        ct.save_chunk(
            calibration_file, ({"spec": s, "trace": trace(store, s, tickets(s))} for s in control)
        )
    elif not resume:
        raise FileExistsError(calibration_file)
    cut = calibration_rows(calibration_file, control)
    print("Calibrated", len(control), cut, flush=True)
    pending = out / "journal"
    pending.mkdir(exist_ok=True)
    batch = []
    for s in cases:
        i = s["index"]
        path = ct.chunk(out, i)
        if path.exists():
            if not resume:
                raise FileExistsError(path)
            continue
        checkpoint = pending / f"{i:04}.json.gz"
        if checkpoint.exists():
            if not resume:
                raise FileExistsError(checkpoint)
            with gzip.open(checkpoint, "rt") as f:
                row = json.load(f)
        else:
            row = episode(store, s)
            ct.save_chunk(checkpoint, [row])
        replay(s, row)
        batch.append(row)
        print(
            i + 1,
            len(cases),
            s["hot"],
            s["sham"],
            round(time.perf_counter() - started, 1),
            flush=True,
        )
        if (i + 1) % BATCH == 0:
            if len(batch) != BATCH:
                raise ValueError("Bad archive length")
            ct.save_chunk(path, batch)
            batch.clear()


def stream(out, store=None):
    env = json.loads((out / "machine.json").read_text())
    if env["seed"] != SEED or env["database"] != db.SHA or env["version"] != version():
        raise ValueError("Different trial or source")
    if store is not None and (
        env["smoke"] != smoke(store) or env["sqlite"] != sqlite3.sqlite_version
    ):
        raise ValueError("Different library or example outputs")
    if len(env["smoke"]) != 64 or any(
        len(row) != 4 or any(type(v) is not bool for v in row) for row in env["smoke"]
    ):
        raise ValueError("Invalid behavior panel")
    cases, control = census()
    cut = calibration_rows(out / "in-control.jsonl.gz", control, store)
    if set(out.glob("records-*.jsonl.gz")) != {ct.chunk(out, i) for i in range(0, COUNT, BATCH)}:
        raise ValueError("Incomplete episode archive")
    for pos in range(0, COUNT, BATCH):
        with gzip.open(ct.chunk(out, pos), "rt") as f:
            for line, s in zip(f, cases[pos : pos + BATCH], strict=True):
                doc = json.loads(line)
                guard = {m: all(env["smoke"][ct.assigned(s, m)]) for m in domain(s)}
                yield s, doc, cut, guard, replay(s, doc, store)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/paths"))
    cli.add_argument("--data", type=Path, default=Path("data/sakila"))
    cli.add_argument("--fetch", action="store_true")
    group = cli.add_mutually_exclusive_group()
    for name in ("smoke", "resume", "verify", "verify-source"):
        group.add_argument("--" + name, action="store_true")
    args = cli.parse_args()
    if args.verify:
        n = sum(1 for _ in stream(args.out))
    else:
        path = obtain(args.data / db.FILE, db.URL, db.SHA, args.fetch)
        with db.Store(path) as store:
            if args.smoke:
                print("Checked edge panels", sum(map(all, smoke(store))), "of 64")
                return
            if not args.verify_source:
                record(args.out, store, args.resume)
            n = sum(1 for _ in stream(args.out, store))
    print("Verified", n, "deployment decisions")


if __name__ == "__main__":
    main()
