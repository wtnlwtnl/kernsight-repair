"""One job with all fifteen reports and two shared Polars engine overrides."""

from __future__ import annotations

import argparse
import contextlib
import gzip
import hashlib
import json
import os
import platform
import random
import time
from pathlib import Path

import engine_runtime as rt
import engine_trial as individual

from kernsight import engine_inputs as data
from kernsight import jobs, monitor, pilot

SEED = 4892011
COUNT = 80
CHANGES = {
    "primary": ("2.0.0", 8192),
    "larger": ("2.0.0", 65536),
    "later": ("2.2.0", 8192),
    "later_large": ("2.2.0", 65536),
}
SITES = (
    sum(1 << i for i, q in enumerate(data.TASKS) if q.startswith("G")),
    sum(1 << i for i, q in enumerate(data.TASKS) if q.startswith("J")),
)
BINDING = (0, *SITES, SITES[0] | SITES[1])


def programs():
    local = Path(__file__)
    return individual.programs() | {
        local.name: hashlib.sha256(local.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    }


def cases():
    gen = random.Random(SEED)
    specs = [
        {
            "cell": cell,
            "release": v,
            "size": n,
            "sham": j >= 16,
            "rep": j % 16,
            "change": gen.randint(20, 28),
        }
        for cell, (v, n) in CHANGES.items()
        for j in range(20)
    ]
    gen.shuffle(specs)
    return [dict(s, index=i) for i, s in enumerate(specs)]


def schedule(s):
    offset = (SEED << 24) + (s["index"] << 10)
    previous = s["release"] if s["sham"] else rt.VERSIONS[0]
    for i in range(3):
        yield "warm", previous, offset + i, [0], False
    for i in range(s["change"] + 12):
        v = previous if i < s["change"] else s["release"]
        yield "monitor", v, offset + 8 + i, [0], True
    for part, tickets in (
        ("decision", range(offset + 64, offset + 83)),
        ("held", range(offset + 128, offset + 192)),
        ("check", data.BOUNDARY),
    ):
        for token in tickets:
            arms = list(range(4))
            random.Random(f"{SEED}/{s['index']}/{token}").shuffle(arms)
            yield part, s["release"], token, arms, part != "check"


def episode(s, engines):
    record = []
    for phase, v, token, order, timed in schedule(s):
        pins = [BINDING[a] for a in order]
        block = engines[v].block(data.TASKS, s["size"], token, pins, timed)
        record.append([phase, v, block])
    return {"spec": s, "log": record}


def parse(doc, s):
    if doc.get("spec") != s or set(doc) != {"spec", "log"}:
        raise ValueError("Changed release schedule")
    history, decision, held = [], [], []
    checks = dict.fromkeys(range(4), True)
    invalid = 0
    for (phase, v, token, order, timed), (label, w, record) in zip(
        schedule(s), doc["log"], strict=True
    ):
        ticket, pins, elapsed, matches = record
        if (label, w, ticket, pins) != (phase, v, token, [BINDING[a] for a in order]):
            raise ValueError("Phase, version, input or order changed")
        times = {}
        valid = {}
        for a, t, ok in zip(order, elapsed, matches, strict=True):
            if (
                len(t) != len(data.TASKS)
                or len(t) != len(ok)
                or any(type(x) is not bool for x in ok)
                or any(type(x) is not int or not (x > 0 if timed else x == 0) for x in t)
            ):
                raise ValueError("Invalid or incomplete response")
            times[a] = tuple(t)
            valid[a] = all(ok)
            invalid += len(ok) - sum(ok)
        if not valid[0]:
            raise ValueError("Failed control")
        if phase == "check":
            checks = {a: checks[a] and valid[a] for a in checks}
        elif phase == "monitor":
            history.append(jobs.Observation(times[0], (1,) * len(data.TASKS)))
        elif phase in ("decision", "held"):
            target = held if phase == "held" else decision
            target.append(pilot.Block(ticket, tuple(order), times, valid))
    return monitor.Stream.from_records(history), decision, held, checks, invalid


def stream(out):
    meta = json.loads((out / "machine.json").read_text())
    if (
        meta["seed"] != SEED
        or meta["programs"] != programs()
        or len(meta["cpus"]) != 1
        or set(meta["workers"]) != set(rt.VERSIONS)
        or any(
            meta["workers"][v]["polars"] != v or meta["workers"][v]["threads"] != 1
            for v in rt.VERSIONS
        )
    ):
        raise ValueError("Different worker or measurement code")
    with gzip.open(out / "trials.jsonl.gz", "rt") as f:
        for line, s in zip(f, cases(), strict=True):
            yield s, parse(json.loads(line), s)


def measure(out, envs, resume):
    start = time.perf_counter()
    archive = out / "trials.jsonl.gz"
    journal = out / "journal"
    meta = out / "machine.json"
    if archive.exists() or (journal.exists() and not resume):
        raise FileExistsError("Supply fresh output or --resume an incomplete study")
    journal.mkdir(parents=True, exist_ok=True)
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) != 1:
        raise ValueError("Pin a single CPU")
    ready = rt.preflight(envs)
    with contextlib.ExitStack() as stack:
        workers = {v: stack.enter_context(rt.engine(envs, v)) for v in rt.VERSIONS}
        if {v: e.env for v, e in workers.items()} != ready:
            raise ValueError("Worker environment changed")
        info = {
            "seed": SEED,
            "cpus": cpus,
            "workers": ready,
            "programs": programs(),
            "arch": platform.machine(),
        }
        if meta.exists():
            if not resume or json.loads(meta.read_text()) != info:
                raise ValueError("Different measurement environment")
        else:
            with meta.open("x") as f:
                json.dump(info, f, indent=2)
                f.write("\n")
        for s in cases():
            index = s["index"]
            file = journal / f"{index:02}.json.gz"
            if file.exists():
                with gzip.open(file, "rt") as f:
                    parse(json.load(f), s)
            else:
                doc = episode(s, workers)
                parse(doc, s)
                individual.save(file, [doc])
            print(
                "completed",
                index + 1,
                "of",
                COUNT,
                round(time.perf_counter() - start, 1),
                flush=True,
            )

    def contents():
        for i in range(COUNT):
            with gzip.open(journal / f"{i:02}.json.gz", "rt") as f:
                yield json.load(f)

    individual.save(archive, contents())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--envs", type=Path, default=Path("runs/polars-env"))
    p.add_argument("--out", type=Path, default=Path("runs/suite"))
    flags = p.add_mutually_exclusive_group()
    flags.add_argument("--resume", action="store_true")
    flags.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not args.verify:
        measure(args.out, args.envs, args.resume)
    print("verified", sum(1 for _ in stream(args.out)), "whole-suite transcripts")


if __name__ == "__main__":
    main()
