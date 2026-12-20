"""One fixed stream for each build of the snmalloc intervention and offline replay."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import random
import re
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path

from kernsight import (
    deadlines,
    grades,
    jobs,
    minimal,
    monitor,
    order_game,
    order_rule,
    pilot,
    serial,
    shadow,
)

if __package__:
    from . import copy_build as build
else:
    import copy_build as build

SEED = 7384642
ALL = tuple(build.ARMS)
SIZES = build.sizes()
HEADER = b"size, checked, unchecked, platform\n"
COUNTS = (1, 1, 1)
ARCHIVE = "blocks.jsonl.gz"
MODULES = (deadlines, grades, jobs, minimal, monitor, order_game, order_rule, pilot, serial, shadow)
LENGTHS = tuple(i for i in SIZES for _ in range(10))


def sha(b):
    return hashlib.sha256(b).hexdigest()


def signed(source):
    return build.native.digest(source)


def stamp(out):
    return {
        **build.identity(),
        **{
            p.name: signed(p)
            for p in [
                Path(__file__),
                *(Path(m.__file__) for m in MODULES),
                out / "builds.json",
                out / "checks.jsonl",
            ]
        },
    }


def schedule():
    modes = [(mode, driver) for mode in build.MODES for driver in build.DRIVERS]
    random.Random(SEED).shuffle(modes)
    for mode, driver in modes:
        name = mode + "/" + driver
        yield name, random.Random(f"{SEED}/{name}/m").randint(4, 12)


def check(out, binaries):
    info = json.loads((out / "builds.json").read_bytes())
    if info["sources"] != build.identity() or info["archives"] != {
        key: build.native.META["archives"][key + ".tar.gz"]["sha256"]
        for key in (build.OLD, build.NEW)
    }:
        raise ValueError("Build sources differ")
    rows = [json.loads(x) for x in (out / "checks.jsonl").read_text().splitlines()]
    identifiers = [(m, a) for m in build.MODES for a in ALL]
    status = {}
    sources = {}
    for (mode, arm), row in zip(identifiers, rows, strict=True):
        if row["mode"] != mode or row["arm"] != arm or row["commands"] != build.commands(mode):
            raise ValueError("Build mismatch")
        input_hashes = row["input"]
        if input_hashes[build.UNIT] != build.identity()["copy_oracle.cpp"]:
            raise ValueError("Unexpected byte check")
        if input_hashes != sources.setdefault(arm, input_hashes):
            raise ValueError("Inconsistent source across modes")
        if sorted(row["binaries"]) != sorted(build.PROGRAMS) or any(
            x["code"] != 0 for x in row["compiler"].values()
        ):
            raise ValueError("Inconsistent build")
        if binaries:
            folder = out / "build" / (mode + "-" + build.ARMS[arm])
            if input_hashes != build.hashes(folder / "source") or row["binaries"] != {
                k: signed(folder / "build" / k) for k in build.PROGRAMS
            }:
                raise ValueError("Executable or source changed")
        count = len(build.oracle_sizes())
        tests = row["tests"]
        oracle, func = tests["oracle"], tests["functional"]
        valid = oracle["code"] == 0 and oracle["stdout"] == sha(
            f"bytes and returns OK {count} x 2\n".encode()
        )
        if oracle["lengths"] != count or oracle["ok"] != valid or func["ok"] != (func["code"] == 0):
            raise ValueError("Different behavior checks")
        ok = valid and func["ok"]
        if row["ok"] != ok:
            raise ValueError("Incorrect combined guard")
        status[mode, arm] = ok
    if len({x[build.IMPL] for x in sources.values()}) != 4 or any(
        len({x[k] for x in sources.values()}) != 1 for k in build.PROGRAMS.values()
    ):
        raise ValueError("Unexpected code or driver change")
    return status


def parse(stdout):
    if not stdout.startswith(HEADER):
        raise ValueError("Unexpected benchmark header")
    lines = stdout[len(HEADER) :].splitlines()
    values = []
    for size, line in zip(LENGTHS, lines, strict=True):
        tokens = line.split(b", ")
        if (
            len(tokens) != 4
            or tokens[0] != str(size).encode()
            or not all(x.isdigit() for x in tokens[1:])
        ):
            raise ValueError("Unexpected length, field or reading")
        values.extend(map(int, tokens[1:]))
    return values


def timing(values, expected):
    """Replay printed order and digest, reducing rows to contiguous stage durations."""
    if len(values) != 3 * len(LENGTHS) or any(
        type(x) is not int or not 0 <= x < 2**53 for x in values
    ):
        raise ValueError("Missing or malformed benchmark clock")
    check_hash = hashlib.sha256(HEADER)
    elapsed = [[0] * 3 for _ in range(3)]
    for i, length in enumerate(LENGTHS):
        x, y, z = values[3 * i : 3 * i + 3]
        check_hash.update(f"{length}, {x}, {y}, {z}\n".encode())
        bucket = 0 if length <= 16 else (1 if length < 512 else 2)
        for j, dt in enumerate((x, y, z)):
            elapsed[j][bucket] += dt
    if check_hash.hexdigest() != expected or min(v for col in elapsed for v in col) <= 0:
        raise ValueError("Cannot reproduce raw CSV or phase totals")
    return tuple(tuple(v) for v in elapsed)


def invoke(out, name, arm):
    mode, driver = name.split("/")
    token = mode + "-" + build.ARMS[arm]
    log, stdout, _ = build.run(out / "build", token, ["/build/" + driver], 90)
    result = {"arm": arm, "process": log, "values": None}
    if log["code"] == 0:
        try:
            x = parse(stdout)
            timing(x, log["stdout"])
        except ValueError:
            return result
        result["values"] = x
    return result


def trial_input(result, arm):
    process = result["process"]
    if (
        result["arm"] != arm
        or type(process["ns"]) is not int
        or process["ns"] <= 0
        or any(not re.fullmatch("[a-f0-9]{64}", process[k]) for k in ("stdout", "stderr"))
    ):
        raise ValueError("Invalid process identity")
    if result["values"] is None:
        return None
    if type(process["code"]) is not int or process["code"] != 0:
        raise ValueError("Unsuccessful invocation has measurements")
    return timing(result["values"], process["stdout"])


@dataclass
class Episode:
    name: str
    m: int
    guards: dict
    warm: list = field(default_factory=list)
    pairs: list = field(default_factory=list)
    bits: list = field(default_factory=list)
    screen: list = field(default_factory=list)
    confirmation: list = field(default_factory=list)
    choices: list = field(default_factory=list)
    held: list = field(default_factory=lambda: [[], []])
    calls: list = field(default_factory=list)
    alarm: int | None = None
    rank: tuple = (0, 2)
    target: minimal.Target | None = None
    proposed: deadlines.Plan | None = None
    plan: deadlines.Plan | None = None
    failure: list | None = None


class InvalidMeasurement(Exception):
    pass


def episode(name, m, guards, obtain):
    e = Episode(name, m, guards)
    if not guards[0] or not guards[5]:
        e.failure = ["endpoint", 0]
        return e

    def rng(tag):
        return random.Random(f"{SEED}/{name}/{tag}")

    def ask(phase, i, arms, randomize=False):
        template = [name, phase, i, list(arms)]
        doc = obtain(template, randomize)
        bit = doc["bit"]
        if template != doc["spec"] or type(doc["started"]) is not int or doc["started"] <= 0:
            raise ValueError("Different invocation template")
        if (randomize and (type(bit) is not int or bit not in (0, 1))) or (
            not randomize and bit is not None
        ):
            raise ValueError("Incorrect randomization")
        order = arms[::-1] if bit else arms
        items = []
        invalid = None
        for result, arm in zip(doc["items"], order, strict=True):
            times = trial_input(result, arm)
            e.calls.append((phase, i, arm, times, result["process"]["ns"]))
            if times is None:
                if invalid is None:
                    invalid = arm
            else:
                items.append(times[1])
        if invalid is not None:
            raise InvalidMeasurement(phase, i, invalid)
        return bit, tuple(order), items

    def matched(phase, i, arms, randomize=False):
        bit, order, items = ask(phase, i, arms, randomize)
        if randomize:
            e.choices.append(order_rule.Orientation(tuple(arms), bit))
        return pilot.Block(
            i, order, dict(zip(order, items, strict=True)), {a: guards[a] for a in order}
        )

    try:
        for j in range(16):
            e.warm.append(ask("warm", j, [5])[2][0])
        reference = shadow.Reference.from_times(e.warm)
        watch = serial.Watch()
        for j in range(24):
            bit, _, items = ask("monitor", j, [5 if j < m else 0, 5], True)
            live, old = items[bit], items[1 - bit]
            e.pairs.append((live, old))
            e.bits.append(bit)
            if watch.alarm is None:
                watch.add(reference.vote(live, old))
        e.alarm = watch.alarm
        if e.alarm is not None:
            # Do not expose later monitoring rows to the projection.
            visible = [*e.warm, *(pair[0] for pair in e.pairs[: e.alarm])]
            stream = monitor.Stream.from_records([jobs.Observation(x, COUNTS) for x in visible])
            e.rank = tuple(k for k in stream.rank(15 + e.alarm, "projection") if k in (0, 2))
        e.target = minimal.Target(tuple(v * 0.75 for v in reference.twice), (0, 2))
        draw = rng("pilot")
        e.screen = [matched("pilot", i, draw.sample(ALL, 4)) for i in range(3)]
        e.proposed = deadlines.plan(e.screen, e.target, e.rank)
        if e.proposed and e.alarm is not None:
            e.plan = serial.prepare(e.proposed, e.alarm)
        if e.plan:
            if e.plan.cost != 64:
                raise ValueError("Changed decision budget")
            draw = rng("confirm")
            rest = e.plan.arms[1:]
            for j in range(e.plan.design.n):
                arms = [0, *draw.sample(rest, len(rest))]
                e.confirmation.append(matched("confirm", 3 + j, arms, True))
        draw = rng("assess")
        for i in range(20):
            order = [0, *draw.sample(ALL[1:], 3)]
            for side in draw.sample([0, 1], 2):
                e.held[side].append(matched("assess", 100 + i, order[::-1] if side else order))
    except InvalidMeasurement as error:
        e.failure = list(error.args)
    return e


def walk(out, guards, obtain):
    for name, m in schedule():
        table = {arm: guards[name.split("/")[0], arm] for arm in ALL}
        yield episode(name, m, table, obtain)


def stream(out):
    doc = json.loads((out / "machine.json").read_bytes())
    if (
        doc["seed"] != SEED
        or doc["sources"] != stamp(out)
        or len(doc["affinity"]) != 1
        or doc["arch"] != "x86_64"
    ):
        raise ValueError("Trial inputs or adapter changed")
    with gzip.open(out / ARCHIVE, "rt") as f:

        def replay(spec, randomize):
            line = f.readline()
            if not line:
                raise ValueError("Missing block")
            return json.loads(line)

        yield from walk(out, check(out, False), replay)
        if f.readline():
            raise ValueError("Unexpected measurement")


def collect(out, resume):
    guards = check(out, True)
    if len(os.sched_getaffinity(0)) != 1 or platform.machine() != "x86_64":
        raise ValueError("Need a single pinned x86-64 CPU")
    header = {
        "seed": SEED,
        "affinity": sorted(os.sched_getaffinity(0)),
        "sources": stamp(out),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "kernel": platform.release(),
    }
    if (out / ARCHIVE).exists():
        raise ValueError("Trial already complete")
    machine = out / "machine.json"
    journal = out / "journal.jsonl"
    lock = out / "pending.json"
    if lock.exists():
        raise ValueError("Interrupted block requires examination")
    if resume:
        if json.loads(machine.read_bytes()) != header or not journal.exists():
            raise ValueError("Different runtime or work log")
        with journal.open("rb") as f:
            previous = f.readlines()
        if any(not l.endswith(b"\n") for l in previous):
            raise ValueError("Truncated launch")
    else:
        previous = []
        if journal.exists():
            raise ValueError("Unclaimed journal")
        with machine.open("x") as f:
            json.dump(header, f, indent=2)
            f.write("\n")
    start = time.monotonic()
    pos = 0
    with journal.open("a" if resume else "x") as f:

        def sample(spec, randomize):
            nonlocal pos
            pos += 1
            if pos <= len(previous):
                return json.loads(previous[pos - 1])
            bit = secrets.randbits(1) if randomize else None
            row = {"spec": spec, "bit": bit, "started": time.time_ns()}
            with lock.open("x") as stamp_file:
                json.dump(row, stamp_file)
                stamp_file.flush()
                os.fsync(stamp_file.fileno())
            order = spec[3][::-1] if bit else spec[3]
            row["items"] = [invoke(out, spec[0], a) for a in order]
            print(json.dumps(row, separators=(",", ":")), file=f, flush=True)
            os.fsync(f.fileno())
            lock.unlink()
            if pos % 5 == 0:
                print(pos, *spec[:3], round(time.monotonic() - start, 2), flush=True)
            return row

        for panel in walk(out, guards, sample):
            print(
                "finished",
                panel.name,
                len(panel.calls),
                panel.failure,
                round(time.monotonic() - start, 2),
                flush=True,
            )
        if pos < len(previous):
            raise ValueError("Unclaimed previous records")
    tmp = out / "compressed.tmp"
    with (
        journal.open("rb") as f,
        tmp.open("xb") as w,
        gzip.GzipFile(filename="", fileobj=w, mode="wb", mtime=0, compresslevel=6) as g,
    ):
        for line in f:
            g.write(line)
    tmp.replace(out / ARCHIVE)
    print("Verified launches", sum(len(case.calls) for case in stream(out)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=build.WORK)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    if args.verify:
        print("Verified launches", sum(len(case.calls) for case in stream(args.out)))
    else:
        collect(args.out, args.resume)
