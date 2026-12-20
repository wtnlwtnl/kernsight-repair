"""Chronological execution and independent readback for the reported Chainer workload."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import random
import re
import time
from pathlib import Path

import chainer_runtime as rt

from kernsight import deadlines, grades, jobs, minimal, monitor, pilot

SEED = 548242019
CHANGE = 23
AFTER = 12
DRAWS = 20
RANK = (0, 1)
ARMS = (0, 1, 2, 3)
ARCHIVE = "launches.jsonl.gz"


def source():
    return {
        p.name: rt.digest(p)
        for p in [
            Path(__file__),
            Path(rt.__file__),
            rt.WORKER,
            rt.LOCK,
            *(Path(mod.__file__) for mod in (deadlines, grades, jobs, minimal, monitor, pilot)),
        ]
    }


def inventory(answer):
    """The parent can expose different fixture names from the installed change."""
    return tuple(answer[k] for k in ("n", "distinct", "order", "outcomes"))


def validate(answer):
    if answer.get("timeout"):
        raise ValueError("An attempt did not finish")
    v = answer["ns"]
    if (
        len(v) != 3
        or any(type(x) is not int or x <= 0 for x in v)
        or sum(v[:2]) > v[2]
        or v[2] > answer["elapsed"]
        or answer["peak_kib"] <= 0
        or any(not re.fullmatch("[0-9a-f]{64}", answer[k]) for k in ("order", "names", "outcomes"))
    ):
        raise ValueError("Inconsistent duration or outcome digest")
    n = answer["n"]
    steps = answer["steps"]
    valid = (
        answer["exit"] == 0
        and answer["aligned"] is True
        and not answer["errors"]
        and not answer["messages"]
        and 0 < answer["distinct"] <= n
        and all(
            k in ("setup/passed", "setup/skipped", "teardown/passed", "teardown/skipped")
            and type(value) is int
            and value > 0
            for k, value in steps.items()
        )
        and all(
            sum(v for k, v in steps.items() if k.startswith(tag)) == n
            for tag in ("setup/", "teardown/")
        )
    )
    if answer["valid"] is not bool(valid):
        raise ValueError("Invalidity was recorded inconsistently")
    return valid


def specs(phase, i, arms):
    tag = f"{SEED}/{phase}/{i}"
    token = random.Random(tag + "/input").getrandbits(32)
    order = list(arms)
    random.Random(tag + "/order").shuffle(order)
    return [[phase, i, token, arm] for arm in order]


def run(invoke):
    """Request the next program only after the applicable observations exist."""
    seen = set()
    reference = None

    def group(phase, i, arms):
        table = {}
        for spec in specs(phase, i, arms):
            token, arm = spec[2:]
            if token in seen or arm in table:
                raise ValueError("Duplicate block or binding")
            table[arm] = invoke(spec)
        seen.add(token)
        return token, table

    history = []
    alarm = None
    for i in range(CHANGE + AFTER):
        role = "previous" if i < CHANGE else 0
        _, table = group("monitor", i, [role])
        row = table[role]
        if not validate(row):
            raise ValueError("Invalid control in release trace")
        reference = reference or inventory(row)
        if reference != inventory(row):
            raise ValueError("Changed test selection or setup status")
        history.append(jobs.Observation(tuple(row["ns"][:2]), (1, 1)))
        if len(history) > monitor.WARM:
            chart = monitor.Stream.from_records(history)
            alarm = chart.first("combined", "contract", 1)
            if alarm is not None:
                break

    target = minimal.Target(tuple(map(float, 1.5 * chart.expected[0])), RANK)

    def block(phase, i, arms):
        token, draws = group(phase, i, arms)
        control = draws[0]
        if not validate(control) or inventory(control) != reference:
            raise ValueError("Invalid installed program")
        moments = {k: tuple(r["ns"][:2]) for k, r in draws.items()}
        valid = {
            k: validate(r) and inventory(r) == reference and r["names"] == control["names"]
            for k, r in draws.items()
        }
        return pilot.Block(token, tuple(draws), moments, valid)

    screen = [block("pilot", i, ARMS) for i in range(3)]
    plan = deadlines.plan(screen, target, RANK)
    fresh = []
    if plan:
        if (plan.design.n, plan.design.k) != (16, 12):
            raise ValueError("Unexpected design")
        fresh = [block("confirmation", i, plan.arms) for i in range(16)]
    held = [block("assessment", i, ARMS) for i in range(DRAWS)]
    return chart, alarm, target, screen, plan, fresh, held


def replay(records):
    rows = iter(records)

    def invoke(spec):
        r = next(rows, None)
        if not r or r["spec"] != spec:
            raise ValueError("Missing or out-of-order measurement")
        return r["result"]

    trial = run(invoke)
    if next(rows, None) is not None:
        raise ValueError("Unscheduled measurement")
    return trial


def read(out):
    ready = json.loads((out / "ready.json").read_text())
    meta = json.loads((out / "machine.json").read_text())
    machine = ready["machine"]
    if (
        ready["part"] not in rt.OPTIONS
        or meta["ready"] != ready
        or meta["sources"] != source()
        or meta["seed"] != SEED
        or machine["index"] != rt.it.version()
        or len(machine["affinity"]) != 1
        or machine["archive"] != rt.SHA256
        or any(meta["sources"][name] != h for name, h in machine["sources"].items())
    ):
        raise ValueError("Changed measurement sources or dependencies")
    with gzip.open(out / ARCHIVE, "rt") as f:
        log = [json.loads(row) for row in f]
    return ready, log, replay(log)


def measure(args):
    begin = time.perf_counter()
    out = args.out
    ready = json.loads((out / "ready.json").read_text())
    dest = out / "machine.json"
    journal = out / "progress.jsonl"
    if len(os.sched_getaffinity(0)) != 1:
        raise ValueError("Use a single CPU")
    with rt.unpack(args) as (runner, machine):
        if machine != ready["machine"] or ready["part"] not in rt.OPTIONS:
            raise ValueError("Preflight required with these sources, binaries and affinity")
        meta = {"seed": SEED, "ready": ready, "sources": source()}
        if args.resume:
            if json.loads(dest.read_text()) != meta:
                raise ValueError("Cannot resume under changed conditions")
        elif any(x.exists() for x in (dest, journal, out / ARCHIVE)):
            raise ValueError("Use --resume or a new destination")
        else:
            dest.write_text(json.dumps(meta) + "\n")
        records = (
            [json.loads(r) for r in journal.read_text().splitlines()] if journal.exists() else []
        )
        position = 0
        with journal.open("a") as f:

            def execute(spec):
                nonlocal position
                if position < len(records):
                    record = records[position]
                    if record["spec"] != spec:
                        raise ValueError("Unexpected recorded launch")
                else:
                    row = runner.launch(spec[-1], ready["part"], spec[2])
                    record = {"spec": spec, "result": row}
                    f.write(json.dumps(record, allow_nan=False) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                    print(
                        position,
                        spec[0],
                        spec[1],
                        round(time.perf_counter() - begin, 2),
                        flush=True,
                    )
                    records.append(record)
                position += 1
                return record["result"]

            run(execute)
        if position != len(records):
            raise ValueError("Extra measurement")
        replay(records)
        if (out / ARCHIVE).exists():
            read(out)
            return
        temp = out / (ARCHIVE + ".part")
        with gzip.open(temp, "wt", compresslevel=9) as f:
            for row in records:
                f.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
        temp.replace(out / ARCHIVE)
        read(out)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    rt.cli_options(cli)
    cli.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    measure(args)


if __name__ == "__main__":
    main()
