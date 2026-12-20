"""Randomized comparison of shared and separately prepared Polars requests.

Every episode consumes an earlier release prefix. Neither decision can see
the other decision, or an assessment record. The worker remains unchanged.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import random
import time
from pathlib import Path

import engine_runtime as rt
import engine_trial as et

from kernsight import deadlines as dd
from kernsight import engine_inputs as data
from kernsight import pilot

SEED = 54430341
COUNT = 316
V = "2.0.0"
ORDERS = ("shared", "separate")
ALL = tuple(range(8))


def programs():
    p = Path(__file__)
    return et.programs() | {
        p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    }


def positions(index, phase):
    first = random.Random(f"{SEED}/{phase}/{index}").getrandbits(1)
    return list(ORDERS[:: 1 if first == 0 else -1])


def cases(engine):
    triggered = []
    for s, _, x in et.stream(engine):
        if s["group"] != "primary" or not x.rank:
            continue
        if s["release"] != V or x.t < s["change"] or len(x.rank) != 3:
            raise ValueError("Original episode changed")
        i = s["index"]
        triggered.append(
            (
                {
                    "index": i,
                    "keys": s["keys"],
                    "size": s["size"],
                    "sham": s["sham"],
                    "onset": x.t,
                    "decision": positions(i, "decision"),
                    "held": positions(i, "held"),
                },
                x.target,
                x.rank,
            )
        )
    if len(triggered) != COUNT or sum(x[0]["sham"] for x in triggered) != 12:
        raise ValueError("Incorrect trial census")
    random.Random(SEED).shuffle(triggered)
    return triggered


def order(s, token, arms):
    seq = list(ALL)
    random.Random(f"{SEED}/order/{s['index']}/{token}").shuffle(seq)
    return [a for a in seq if a in arms]


class Tape:
    def __init__(self, s, worker=None, log=None):
        if (log is None) == (worker is None):
            raise ValueError("Use a measured tape or a live worker")
        self.s, self.worker, self.log = s, worker, log if log is not None else []
        self.position = 0

    def block(self, key, mode, token, arms, timed=True):
        expected = order(self.s, token, arms)
        if len(expected) != len(arms) or 0 not in expected or mode not in ORDERS:
            raise ValueError("Incorrect mode or binding set")
        chunks = [expected] if mode == "shared" else [[a] for a in expected]
        if self.worker is not None:
            self.log.append(
                [
                    key,
                    mode,
                    [
                        self.worker.block(self.s["keys"], self.s["size"], token, subset, timed)
                        for subset in chunks
                    ],
                ]
            )
        if self.position >= len(self.log):
            raise ValueError("Missing request")
        phase, procedure, answers = self.log[self.position]
        self.position += 1
        if phase != key or procedure != mode or len(chunks) != len(answers):
            raise ValueError("Changed phase or preparation")
        elapsed = {}
        good = {}
        for (ticket, sequence, durations, valid), subset in zip(answers, chunks, strict=True):
            if token != ticket or sequence != subset:
                raise ValueError("Input or binding order changed")
            for a, times, flags in zip(subset, durations, valid, strict=True):
                if (
                    len(times) != 3
                    or len(flags) != 3
                    or any(type(z) is not bool for z in flags)
                    or any(type(z) is not int or not (z > 0 if timed else z == 0) for z in times)
                ):
                    raise ValueError("Incomplete query")
                elapsed[a] = tuple(times)
                good[a] = all(flags)
        if not good[0]:
            raise ValueError("Control result mismatch")
        if not timed:
            return good
        return pilot.Block(token, tuple(expected), elapsed, good)


def decide(tape, mode, start, target, rank):
    screen = [tape.block("pilot", mode, start + i, (0, *pilot.family(rank))) for i in range(3)]
    plan = dd.plan(screen, target, rank)
    if not plan:
        return None, screen, -1
    fresh = [tape.block("confirm", mode, start + 8 + i, plan.arms) for i in range(plan.design.n)]
    result = plan.confirm(fresh, dict.fromkeys(plan.arms, True))
    return plan, screen + fresh, result.level


def process(spec, tape, timing):
    s, target, rank = spec
    start = (SEED << 24) + (s["index"] << 10)
    pending = {}
    spans = []
    for mode in s["decision"]:
        t = time.perf_counter_ns()
        pending[mode] = decide(tape, mode, start, target, rank)
        if timing is None:
            spans.append(time.perf_counter_ns() - t)
    check = dict.fromkeys(ALL, True)
    for token in data.BOUNDARY:
        ok = tape.block("check", "separate", token, ALL, timed=False)
        check = {a: check[a] and ok[a] for a in ALL}
    decisions = {}
    for mode, (plan, records, raw) in pending.items():
        level = -1 if not plan else plan.confirm(records[3:], check).level
        if level > raw:
            raise ValueError("A behavior check has increased a claim")
        decisions[mode] = {
            "arm": plan.rule.default if plan else 0,
            "raw": raw,
            "level": level,
            "cost": sum(len(x.order) for x in records),
        }
    held = {}
    for mode in s["held"]:
        t = time.perf_counter_ns()
        held[mode] = [tape.block("assess", mode, start + 128 + i, ALL) for i in range(64)]
        if timing is None:
            spans.append(time.perf_counter_ns() - t)
    if timing is not None:
        spans = timing
    if (
        len(spans) != 4
        or any(type(x) is not int or x <= 0 for x in spans)
        or tape.position != len(tape.log)
    ):
        raise ValueError("Missing period costs or extra records")
    return {"spec": s, "log": tape.log, "elapsed": spans, "verdicts": decisions}, (
        check,
        pending,
        held,
    )


def parse(doc, spec):
    copy, records = process(spec, Tape(spec[0], log=doc["log"]), doc["elapsed"])
    if doc != copy:
        raise ValueError("Recorded decisions or case identity changed")
    return records


def stream(out, engine):
    env = json.loads((out / "machine.json").read_text())
    if (
        env["seed"] != SEED
        or env["programs"] != programs()
        or env["worker"]["polars"] != V
        or len(env["cpus"]) != 1
        or env["worker"]["threads"] != 1
    ):
        raise ValueError("Worker or program changed")
    with gzip.open(out / "trials.jsonl.gz", "rt") as f:
        for line, spec in zip(f, cases(engine), strict=True):
            doc = json.loads(line)
            yield spec, doc, parse(doc, spec)


def measure(out, engine, envs, resume):
    start = time.perf_counter()
    archive = out / "trials.jsonl.gz"
    journal = out / "journal"
    meta = out / "machine.json"
    if archive.exists() or (journal.exists() and not resume):
        raise FileExistsError("Choose a fresh output or resume an incomplete study")
    journal.mkdir(parents=True, exist_ok=True)
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) != 1:
        raise ValueError("Pin one core")
    jobs = cases(engine)
    ready = rt.preflight(envs)
    with rt.engine(envs, V) as worker:
        if worker.env != ready[V]:
            raise ValueError("Unexpected worker")
        machine = {
            "seed": SEED,
            "cpus": cpus,
            "arch": platform.machine(),
            "worker": worker.env,
            "programs": programs(),
        }
        if meta.exists():
            if not resume or json.loads(meta.read_text()) != machine:
                raise ValueError("Different measurement environment")
        else:
            with meta.open("x") as f:
                json.dump(machine, f, indent=2)
                f.write("\n")
        for i, spec in enumerate(jobs):
            file = journal / f"{i:03}.json.gz"
            if file.exists():
                with gzip.open(file, "rt") as f:
                    parse(json.load(f), spec)
            else:
                doc, _ = process(spec, Tape(spec[0], worker=worker), None)
                parse(doc, spec)
                et.save(file, [doc])
            print(
                "completed",
                i + 1,
                "of",
                len(jobs),
                round(time.perf_counter() - start, 1),
                flush=True,
            )

    def contents():
        for i in range(COUNT):
            with gzip.open(journal / f"{i:03}.json.gz", "rt") as f:
                yield json.load(f)

    et.save(archive, contents())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", type=Path, default=Path("results/engine"))
    p.add_argument("--envs", type=Path, default=Path("runs/polars-env"))
    p.add_argument("--out", type=Path, default=Path("runs/preparation"))
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--resume", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not args.verify:
        measure(args.out, args.engine, args.envs, args.resume)
    print("verified", sum(1 for _ in stream(args.out, args.engine)), "paired periods")


if __name__ == "__main__":
    main()
