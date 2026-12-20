"""One real change in lazy evaluation, paired transitions and per-query fallback.

A live dispatcher and an offline reader drive exactly the same one-shot
state machine.  Selection receives neither held observations nor time labels.
"""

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
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import engine_runtime as rt

from kernsight import deadlines as dd
from kernsight import engine_inputs as data
from kernsight import jobs, minimal, monitor, pilot

SEED = 64821197
PROFILES = {
    "primary": ("2.0.0", 8192, 3),
    "pairs": ("2.0.0", 8192, 2),
    "larger": ("2.0.0", 65536, 2),
    "later": ("2.2.0", 8192, 2),
}
COUNT = 924
HELD = 64


def programs():
    files = [
        rt.LOCK,
        *(
            rt.BASE / "scripts" / ("engine_" + name + ".py")
            for name in ("worker", "runtime", "trial")
        ),
    ]
    files.extend(
        rt.BASE / "kernsight" / (f + ".py")
        for f in (
            "engine_inputs",
            "deadlines",
            "grades",
            "pilot",
            "minimal",
            "ranges",
            "monitor",
            "jobs",
            "contrast",
            "verification",
            "transaction",
            "resources",
        )
    )
    return {
        p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in files
    }


def cases():
    source = random.Random(SEED)
    records = []
    for group, (release, size, d) in PROFILES.items():
        for i, bundle in enumerate(combinations(data.TASKS, d)):
            keys = list(bundle)
            source.shuffle(keys)
            for sham in range(1 + (i % 5 == 0)):
                records.append(
                    {
                        "group": group,
                        "keys": keys,
                        "size": size,
                        "release": release,
                        "sham": bool(sham),
                        "change": source.randint(20, 28),
                    }
                )
    source.shuffle(records)
    for i, s in enumerate(records):
        s.update(index=i, small_first=bool(random.Random(f"periods/{SEED}/{i}").getrandbits(1)))
    if len(records) != COUNT:
        raise ValueError("Incorrect report census")
    return records


def tokens(s):
    ticket = (SEED << 24) + (s["index"] << 10)
    # A gap separates each namespace, even for failed or shortened trials.
    return {
        key: range(ticket + start, ticket + start + n)
        for key, start, n in (
            ("warm", 0, 3),
            ("trace", 8, s["change"] + 12),
            ("pilot", 64, 3),
            ("confirm", 80, 26),
            ("evaluation", 128, HELD),
        )
    }


def permutation(s, token, family):
    arms = list(range(1 << len(s["keys"])))
    random.Random(f"choices/{SEED}/{s['index']}/{token}").shuffle(arms)
    return [m for m in arms if m in family]


class Calls:
    """Read tokens and responses in order. A partial or surplus episode is invalid."""

    def __init__(self, s, *, engines=None, log=None):
        if (engines is None) == (log is None):
            raise ValueError("Choose one data source")
        self.s = s
        self.engines = engines
        self.trials = [] if log is None else log
        self.cursor = 0
        self.call_count = 0
        self.invalid = 0

    def run(self, key, token, arms, *, timed=True, prior=False):
        order = permutation(self.s, token, arms)
        if set(order) != set(arms) or len(order) != len(arms) or 0 not in order:
            raise ValueError("Every block must include its matched control")
        release = "1.44.2" if prior and not self.s["sham"] else self.s["release"]
        if self.engines is not None:
            row = self.engines[release].block(self.s["keys"], self.s["size"], token, order, timed)
            self.trials.append([key, release, row])
        if self.cursor >= len(self.trials):
            raise ValueError("Missing scheduled block")
        label, actual, (ticket, sequence, elapsed, valid) = self.trials[self.cursor]
        self.cursor += 1
        if (
            label != key
            or actual != release
            or ticket != token
            or sequence != order
            or len(elapsed) != len(arms)
            or len(valid) != len(arms)
        ):
            raise ValueError("Input, version, order or number of measurements changed")
        for times, flags in zip(elapsed, valid, strict=True):
            if (
                len(times) != len(self.s["keys"])
                or len(flags) != len(times)
                or any(type(x) is not int or not (x > 0 if timed else x == 0) for x in times)
                or any(type(y) is not bool for y in flags)
            ):
                raise ValueError("Malformed invocation")
        self.call_count += len(arms)
        status = {a: all(values) for a, values in zip(order, valid, strict=True)}
        self.invalid += sum(not v for v in status.values())
        if not status[0]:
            raise ValueError(f"Incorrect control at {key}, input {token}")
        if not timed:
            return status
        values = {a: tuple(v) for a, v in zip(order, elapsed, strict=True)}
        if len(order) == 1:
            return jobs.Observation(values[0], (1,) * len(self.s["keys"]))
        return pilot.Block(token, tuple(order), values, status)


@dataclass
class Replayed:
    t: int | None
    trace: list
    rank: tuple
    target: minimal.Target
    fixed: dd.Plan | None
    decision: list
    level: int
    guard: dict
    held: list
    small: list
    calls: int
    invalid: int


def process(calls):
    s = calls.s
    groups = tokens(s)
    d = len(s["keys"])
    all_versions = tuple(range(1 << d))
    for token in groups["warm"]:
        calls.run("warm", token, (0,), prior=True, timed=False)
    trace = [
        calls.run("trace", token, (0,), prior=i < s["change"])
        for i, token in enumerate(groups["trace"])
    ]
    stream = monitor.Stream.from_records(trace)
    t = stream.first("combined", "contract", 1)
    active = t is not None and t >= s["change"]
    rank = stream.rank(t) if active else ()
    target = minimal.Target(
        tuple((1.5 * stream.expected[0]).tolist()), rank[:2] if active else (0, 1)
    )

    initial = calls.call_count
    proposal = None
    decision = []
    raw_level = level = -1
    live_guard = dict.fromkeys(all_versions, True)
    checks = 0
    installed = [0] * len(all_versions)
    if active:
        screen = [calls.run("pilot", token, (0, *pilot.family(rank))) for token in groups["pilot"]]
        decision.extend(screen)
        proposal = dd.plan(screen, target, rank)
        if proposal is not None:
            fresh = [
                calls.run("confirm", token, proposal.arms)
                for token in groups["confirm"][: proposal.design.n]
            ]
            decision.extend(fresh)
            raw_level = proposal.confirm(fresh, live_guard).level
            if raw_level >= 0:
                # Dispatch the actual mapped bindings on boundary inputs before retaining them.
                needed = proposal.rule.outputs if raw_level >= 1 else {proposal.rule.default}
                for token in data.BOUNDARY:
                    outcomes = calls.run("apply", token, (0, *sorted(needed)), timed=False)
                    checks += len(outcomes)
                    for m, valid in outcomes.items():
                        live_guard[m] &= valid
                report = proposal.confirm(fresh, live_guard)
                level = report.level
                installed = [report.recommend(j) for j in all_versions]
    cost = calls.call_count - initial - checks
    if (
        cost != (proposal.cost if proposal else (len(pilot.family(rank)) + 1) * 3 if active else 0)
        or cost > 80
    ):
        raise ValueError("Wrong intervention budget")
    result = {
        "position": t,
        "rank": list(rank),
        "cost": cost,
        "checks": checks,
        "proposal": proposal.rule.default if proposal else 0,
        "cases": [list(x) for x in proposal.rule.cases] if proposal else [],
        "timing": raw_level,
        "level": level,
        "bindings": installed,
    }
    # No evaluation outcomes can be consulted above this point. Each assessment
    # starts at default. None of these comparisons changes the retained choices.
    guard = dict.fromkeys(all_versions, True)
    for token in data.BOUNDARY:
        status = calls.run("boundary", token, all_versions, timed=False)
        for m, valid in status.items():
            guard[m] &= valid
    if any(not good and guard[a] for a, good in live_guard.items()) or any(
        not guard[a] for a in installed
    ):
        raise ValueError("Inconsistent deterministic edge verdicts")
    periods = ["held"]
    if level >= 1 and s["group"] == "primary":
        periods.insert(0 if s["small_first"] else 1, "small")
    records = {"small": []}
    for label in periods:
        selected = all_versions if label == "held" else proposal.arms
        records[label] = [calls.run(label, token, selected) for token in groups["evaluation"]]
    if calls.cursor != len(calls.trials):
        raise ValueError("Unexpected extra measurements")
    return result, Replayed(
        t,
        trace,
        rank,
        target,
        proposal,
        decision,
        level,
        guard,
        records["held"],
        records["small"],
        calls.call_count,
        calls.invalid,
    )


def episode(s, engines):
    calls = Calls(s, engines=engines)
    result, _ = process(calls)
    return {"spec": s, "log": calls.trials, "result": result}


def parse(doc, s):
    if set(doc) != {"spec", "log", "result"} or doc["spec"] != s:
        raise ValueError("Different Polars job or settings")
    result, replay = process(Calls(s, log=doc["log"]))
    if doc["result"] != result:
        raise ValueError("Reported bindings or trial size changed")
    return replay


def stream(out):
    info = json.loads((out / "machine.json").read_text())
    if (
        info["seed"] != SEED
        or info["programs"] != programs()
        or set(info["workers"]) != set(rt.VERSIONS)
        or any(
            info["workers"][v]["polars"] != v or info["workers"][v]["threads"] != 1
            for v in rt.VERSIONS
        )
    ):
        raise ValueError("Different measurement script or release")
    with gzip.open(out / "trials.jsonl.gz", "rt") as f:
        for s, line in zip(cases(), f, strict=True):
            doc = json.loads(line)
            yield s, doc, parse(doc, s)


def save(dest, docs):
    temporary = dest.with_suffix(".pending")
    with (
        temporary.open("wb") as f,
        gzip.GzipFile(fileobj=f, filename="", mode="wb", mtime=0, compresslevel=5) as out,
    ):
        for doc in docs:
            out.write(json.dumps(doc, separators=(",", ":"), allow_nan=False).encode() + b"\n")
    temporary.replace(dest)


def measure(out, envs, resume):
    start = time.perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    work = out / "journal"
    archive = out / "trials.jsonl.gz"
    meta = out / "machine.json"
    if archive.exists() or (work.exists() and not resume):
        raise FileExistsError("Need a new directory or --resume for a partial experiment")
    work.mkdir(exist_ok=True)
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) != 1:
        raise ValueError("Pin one core with taskset")
    ready = rt.preflight(envs)
    with contextlib.ExitStack() as stack:
        engines = {v: stack.enter_context(rt.engine(envs, v)) for v in rt.VERSIONS}
        if ready != {v: e.env for v, e in engines.items()}:
            raise ValueError("Preflight and worker versions differ")
        info = {
            "seed": SEED,
            "cpus": cpus,
            "workers": ready,
            "programs": programs(),
            "platform": platform.machine(),
        }
        if meta.exists():
            if json.loads(meta.read_text()) != info or not resume:
                raise ValueError("Different trial environment")
        else:
            with meta.open("x") as f:
                json.dump(info, f, indent=2)
                f.write("\n")
        specs = cases()
        for s in specs:
            i = s["index"]
            file = work / f"{i:03}.json.gz"
            if file.exists():
                if not resume:
                    raise FileExistsError(file)
                with gzip.open(file, "rt") as f:
                    doc = json.load(f)
            else:
                doc = episode(s, engines)
                parse(doc, s)
                save(file, [doc])
            parse(doc, s)
            print(
                "completed", i + 1, "of", COUNT, round(time.perf_counter() - start, 1), flush=True
            )

    def contents():
        for i in range(COUNT):
            with gzip.open(work / f"{i:03}.json.gz", "rt") as f:
                yield json.load(f)

    save(archive, contents())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/engine"))
    parser.add_argument("--envs", type=Path, default=Path("runs/polars-env"))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--verify", action="store_true")
    group.add_argument("--resume", action="store_true")
    group.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    if args.preflight:
        rt.preflight(args.envs)
        return
    if not args.verify:
        measure(args.out, args.envs, args.resume)
    print("verified", sum(1 for _ in stream(args.out)), "Polars job transcripts")


if __name__ == "__main__":
    main()
