"""Qualification, chronological trials and readback on the public pytest workloads."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import random
import re
import time
from pathlib import Path

import fedora_runtime as rt
import fedora_select as selection
import live_study

from kernsight import jobs, monitor

SEED = 94782022
CHANGE = 21
AFTER = 12
BLOCKS = {"pilot": 3, "confirm": 16, "assess": 20}
ARCHIVE = "sessions.jsonl.gz"
QUALIFICATION = "qualification.jsonl"


def sources():
    paths = [
        Path(__file__),
        rt.CHILD,
        *(Path(m.__file__) for m in (rt, rt.data, selection, jobs, monitor)),
        *rt.data.assets(),
        selection.BASE / "timings.tsv",
        selection.BASE / "selection.json",
    ]
    return rt.live.identity() | {
        str(p.resolve().relative_to(rt.data.ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in paths
    }


def order():
    names = list(rt.data.load())
    random.Random(SEED).shuffle(names)
    return names


def metadata(runtime):
    return {
        "runtime": runtime,
        "source": sources(),
        "sequence": order(),
        "affinity": sorted(os.sched_getaffinity(0)),
    }


def validate(record):
    """Timing is secondary to identity. Failed alternatives cannot offer a valid miss."""
    if "failure" in record:
        if not record["failure"] or record["elapsed"] <= 0:
            raise ValueError("Invalid runner failure")
        return False
    fields = ("outcomes", "order", "events", "inventory", "unordered")
    if (
        any(not re.fullmatch("[a-f0-9]{64}", record[k]) for k in fields)
        or record["n"] < record["unique"]
        or record["unique"] < 0
        or len(record["ns"]) != 3
        or any(type(t) is not int or t < 0 for t in record["ns"])
        or record["ns"][2] > record["elapsed"]
        or record["rss_kib"] <= 0
        or any(
            type(v) is not int or v < 0
            for bag in ("steps", "collection")
            for v in record[bag].values()
        )
    ):
        raise ValueError("Malformed measurement or test signature")
    return rt.acceptable(record)


def reasons(records):
    if set(records) != {"previous", "installed"}:
        raise ValueError("Incomplete preflight")
    checked = [validate(x) for x in records.values()]
    if not all(checked):
        return "unusable"
    if rt.signature(records["previous"]) != rt.signature(records["installed"]):
        return "changed"
    return "eligible"


def qualification(out, *, allow_partial=False):
    with (out / QUALIFICATION).open() as handle:
        owner = json.loads(next(handle))
        rows = [json.loads(s) for s in handle]
    if (
        owner["source"] != sources()
        or owner["sequence"] != order()
        or len(owner["affinity"]) != 1
        or [r["name"] for r in rows] != order()[: len(rows)]
        or (not allow_partial and len(rows) != len(order()))
    ):
        raise ValueError("Inconsistent source code or workload selection")
    for r in rows:
        if r["status"] != reasons(r["records"]):
            raise ValueError("Changed feasibility criterion")
    return owner, rows


def write(f, row):
    f.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
    f.flush()
    os.fsync(f.fileno())


def qualify(args):
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    with rt.setup(args) as (runner, record):
        owner = metadata(record)
        if len(owner["affinity"]) != 1:
            raise ValueError("Use one logical CPU")
        if args.resume:
            previous, entries = qualification(out, allow_partial=True)
            if owner != previous:
                raise ValueError("Machine changed during preflight")
        else:
            entries = []
        with (out / QUALIFICATION).open("a" if args.resume else "x") as f:
            if not args.resume:
                write(f, owner)
            for name in order()[len(entries) :]:
                item = rt.preflight(runner, name, args.logs)
                if item["status"] != reasons(item["records"]):
                    raise ValueError("Eligibility disagreement")
                write(f, item)
                print(name, item["status"], flush=True)
    checked = qualification(out)[1]
    print("Eligible", sum(r["status"] == "eligible" for r in checked), "/", len(checked))


def duration(r):
    return "ns" in r and min(r["ns"][:2]) > 0


def checks(owner, live, refresh):
    """Use independently recorded lookup oracles, including the disabled static control."""
    current = json.loads((live / "machine.json").read_text())
    previous = json.loads((refresh / "machine.json").read_text())
    builds = owner["runtime"]["builds"]
    if (
        any(builds[k] != current["overlay"]["builds"][k] for k in rt.ALL if k != "D")
        or builds["D"] != previous["overlay"]["builds"]["D"]
        or owner["runtime"]["python"] != current["python"][0]
    ):
        raise ValueError("Source and compatibility checks disagree")
    result = live_study.study(live, refresh)
    if result != json.loads((live / "study.json").read_text()):
        raise ValueError("Archived mutation results disagree")
    static = json.loads((refresh / "study.json").read_text())["checks"]["outcomes"]["D"]
    if static["guard"] or static["late"]:
        raise ValueError("Expected a confirmed live-file failure for D")
    return {a: result["checks"]["outcomes"][a]["guard"] for a in rt.ARMS} | {"D": False}


def episode(name, expected, measure):
    """A query callback sees exactly one invocation at a time, through the first alarm."""
    reference = rt.signature(expected)
    active = False
    history = []
    alarm = None
    interrupted = False
    data = {key: [] for key in BLOCKS}
    rng = random.Random(f"{SEED}/arms/{name}")

    def take(stage, i, arm):
        record = measure([name, stage, i, arm])
        valid = validate(record) and rt.signature(record) == reference
        return (valid, record)

    for i in range(CHANGE + AFTER):
        arm = "previous" if i < CHANGE else "installed"
        valid, observation = take("monitor", i, arm)
        if not valid:
            interrupted = True
            break
        history.append(jobs.Observation(tuple(observation["ns"][:2]), (1, 1)))
        if len(history) > jobs.WARM:
            stream = monitor.Stream.from_records(history)
            alarm = stream.first("combined", "contract", 1)
            if alarm is not None:
                active = alarm >= CHANGE
                break
    for phase, n in BLOCKS.items():
        if phase != "assess" and not active:
            continue
        arms = rt.ASSESS if phase == "assess" else rt.ARMS
        for i in range(n):
            data[phase].append({arm: take(phase, i, arm) for arm in rng.sample(arms, len(arms))})
    return {
        "name": name,
        "alarm": alarm,
        "active": active,
        "interrupted": interrupted,
        "history": history,
        "panels": data,
    }


def episodes(qualification, measure):
    for case in qualification:
        if case["status"] == "eligible":
            yield episode(case["name"], case["records"]["installed"], measure)


def recover(out):
    meta, cases = qualification(out)

    def from_file(source):
        it = iter(source)

        def measure(want):
            row = json.loads(next(it))
            if row["spec"] != want:
                raise ValueError("Launch order differs from plan")
            return row["result"]

        values = list(episodes(cases, measure))
        if next(it, None) is not None:
            raise ValueError("Unexpected later observations")
        return values

    with gzip.open(out / ARCHIVE, "rt") as f:
        values = from_file(f)
    return meta, cases, values


def run(args):
    out = args.out
    prepared, cases = qualification(out)
    if args.verify_source:
        with rt.setup(args) as (_, doc):
            if doc != prepared["runtime"]:
                raise ValueError("Different source trees, tools or wheel set")
        print("Verified source inputs")
        return
    archive = out / ARCHIVE
    progress = out / "progress.jsonl"
    if archive.exists() or progress.exists() != args.resume:
        raise ValueError("Specify the correct trial phase and continuation flag")
    old = [json.loads(line) for line in progress.read_text().splitlines()] if args.resume else []
    with rt.setup(args) as (runner, doc):
        if metadata(doc) != prepared:
            raise ValueError("Campaign setup differs from the qualification")
        index = 0
        start = time.perf_counter()
        with progress.open("a") as f:

            def measure(want):
                nonlocal index
                if index < len(old):
                    if old[index]["spec"] != want:
                        raise ValueError("Interrupted schedule does not match")
                    row = old[index]["result"]
                else:
                    name, phase, i, arm = want
                    row = runner.launch(name, arm)
                    write(f, {"spec": want, "result": row})
                    if index % 20 == 0 or "failure" in row:
                        print(
                            index,
                            name,
                            phase,
                            i,
                            arm,
                            row.get("failure", ""),
                            round(time.perf_counter() - start, 1),
                            flush=True,
                        )
                index += 1
                return row

            for item in episodes(cases, measure):
                print(
                    "Finished", item["name"], index, item["alarm"], item["interrupted"], flush=True
                )
        if index < len(old):
            raise ValueError("Trailing observations in interrupted run")
    temp = out / "sessions.partial"
    temp.write_bytes(gzip.compress(progress.read_bytes(), mtime=0))
    temp.replace(archive)
    print("Verified package schedules", len(recover(out)[2]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    rt.arguments(parser)
    parser.add_argument("--qualify", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--verify-source", action="store_true")
    parser.add_argument("--logs", type=Path)
    args = parser.parse_args()
    if args.qualify:
        qualify(args)
    else:
        run(args)


if __name__ == "__main__":
    main()
