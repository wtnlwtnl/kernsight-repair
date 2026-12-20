"""Time real nested package reads. Execute a stopped policy, then an independent audit."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import platform
import random
import secrets
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import gem_child
import gem_data as data
import language_build as build

from kernsight import (
    deadlines,
    grades,
    jobs,
    live_serial,
    minimal,
    monitor,
    order_game,
    order_range,
    order_rule,
    pilot,
    policy_controls,
    ranges,
    serial,
    shadow,
)

SEED = 80202026
TIMEOUT = 120
MODULES = ("1", "5", "3", "7")  # A, AC, AB, ABC
CHILD = Path(gem_child.__file__).resolve()
ARCHIVE = "requests.jsonl.gz"


def schedule():
    counts = Counter()
    jobs = []
    for entry in data.manifest():
        group = entry["group"]
        counts[group] += 1
        for sham in range(1 + (counts[group] % 5 == 0)):
            name = entry["name"]
            change = 24 if sham else random.Random(f"{SEED}/{name}/switch").randint(4, 12)
            jobs.append((entry, bool(sham), change))
    random.Random(SEED).shuffle(jobs)
    if len(jobs) != 192:
        raise ValueError("Different release count")
    return jobs


def source_id():
    paths = [Path(__file__), data.registry.MANIFEST]
    paths.extend(
        Path(m.__file__)
        for m in (
            data,
            data.registry,
            gem_child,
            build,
            build.data,
            deadlines,
            grades,
            jobs,
            live_serial,
            minimal,
            monitor,
            order_game,
            order_range,
            order_rule,
            pilot,
            policy_controls,
            ranges,
            serial,
            shadow,
        )
    )
    return {p.name: data.sha(p.read_bytes().replace(b"\r\n", b"\n")) for p in paths}


def gates(language):
    tests = json.loads((language / "tests.json").read_text())
    ids = json.loads((language / "inputs.json").read_text())["patches"]["tar"]
    for key in MODULES:
        case = tests["comparisons"][key]
        if case["status"] != "preserved" or case["new_failures"]:
            raise ValueError("A required prior behavior check is missing")
    return ids


def signatures(language, out):
    return {
        "code": source_id(),
        "seed": SEED,
        "modules": gates(language),
        "timeout": TIMEOUT,
        "files": {
            str(p.parent.name) + "/" + p.name: data.sha(p.read_bytes())
            for p in [
                *(language / file for file in ("inputs.json", "build.json", "tests.json")),
                out / "inputs.json",
            ]
        },
    }


def machine(args):
    return dict(
        signatures(args.language, args.out),
        cpu=sorted(os.sched_getaffinity(0)),
        python=sys.version,
        platform=platform.platform(),
    )


def verify_ready(out, language):
    record = json.loads((out / "machine.json").read_text())
    if any(record[k] != v for k, v in signatures(language, out).items()):
        raise ValueError("Implementation, input or upstream test changed")
    archive = json.loads((out / "inputs.json").read_text())
    if set(archive) != {row["name"] for row in data.manifest()}:
        raise ValueError("Different input set")
    return record, archive


def invoke(cache, path, version):
    tree = (cache / "cpython/tarnew").resolve()
    mount = (cache / "tar" / version).resolve()
    cmd, env = build.runtime(tree, mount, {"/read.py": CHILD, "/input.gem": path.resolve()})
    start = time.monotonic_ns()
    try:
        proc = subprocess.run(
            [*cmd, "/read.py"], timeout=TIMEOUT, env=env, capture_output=True, check=False
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "elapsed": time.monotonic_ns() - start}
    elapsed = time.monotonic_ns() - start
    if proc.returncode:
        return {
            "status": "error",
            "code": proc.returncode,
            "elapsed": elapsed,
            "diagnostic": proc.stderr[-1000:].decode("utf8", "replace"),
        }
    return {"status": "ok", "elapsed": elapsed, "metrics": json.loads(proc.stdout)}


def duration(record, version, expected, modules, sha):
    if not isinstance(record["elapsed"], int) or record["elapsed"] < 1:
        raise ValueError("Bad elapsed time")
    if record["status"] in {"error", "timeout"}:
        return None
    if record["status"] != "ok":
        raise ValueError("Unexpected process status")
    met = record["metrics"]
    if met["archive"] != sha or met["module"] != modules[version] or met["rss"] <= 0:
        raise ValueError("Different source or archive")
    times = []
    for result, spec in zip(met["stages"], expected["stages"], strict=True):
        if any(result[k] != spec[k] for k in ("files", "digest")):
            return None
        ns = result["ns"]
        if type(ns) is not int or not 0 < ns < record["elapsed"]:
            raise ValueError("Invalid time")
        times.append(ns)
    if len(times) != 2 or sum(times) >= record["elapsed"]:
        raise ValueError("Invalid step signature")
    return tuple(times)


def mapping(phase, i, arm, change):
    if phase == "monitor" and i < change:
        return MODULES[3]
    return MODULES[arm]


def episode(num, job, archive, modules, read):
    item, sham, change = job
    name = item["name"]
    expected = archive[name]
    logs = []
    if "excluded" in expected:
        return None, logs

    def obtain(phase, i, template, flip):
        key = [num, name, sham, change, phase, i, list(template)]
        block = read(key, flip)
        bit = block["bit"]
        if block["key"] != key or (
            (type(bit) is not int or bit not in (0, 1)) if flip else bit is not None
        ):
            raise ValueError("Different phase, input, template or assignment")
        logs.append(block)
        if block.get("interrupted"):
            if block.get("values"):
                raise ValueError("Inconsistent interruption")
            raise live_serial.Interrupted(phase + "/incomplete-block")
        order = template[::-1] if bit else template
        rows = []
        for pos, record in enumerate(block["values"]):
            arm = order[pos]
            version = mapping(phase, i, arm, change)
            if [arm, version] != [record["arm"], record["version"]]:
                raise ValueError("Different order or version")
            times = duration(record, version, expected, modules, item["sha256"])
            if times is None:
                if len(block["values"]) != pos + 1:
                    raise ValueError("Executed after failure")
                reason = record["status"] if record["status"] != "ok" else "output"
                raise live_serial.Interrupted(phase + "/" + reason)
            rows.append((arm, times))
        return bit, rows

    trial = live_serial.run(
        f"{SEED}/{name}",
        obtain,
        lambda t: t > change,
        dict.fromkeys(range(4), True),
        assess=not sham,
    )
    return trial, logs


def stream(out, language):
    env, archive = verify_ready(out, language)
    with gzip.open(out / ARCHIVE, "rt") as f:

        def take(_key, _flip):
            return json.loads(next(f))

        for i, job in enumerate(schedule()):
            trial, logs = episode(i, job, archive, env["modules"], take)
            yield i, job, trial, logs
        if next(f, None) is not None:
            raise ValueError("Unconsumed timing record")


def replayed(journal):
    if not journal.exists():
        return [], None
    history = []
    pending = None
    with journal.open() as f:
        for line in f:
            if not line.endswith("\n"):
                raise ValueError("Incomplete log entry")
            event = json.loads(line)
            if pending is None:
                if set(event) != {"key", "bit"}:
                    raise ValueError("Expected order commitment")
                pending = event
            else:
                if set(event) not in ({"values"}, {"interrupted"}):
                    raise ValueError("Expected measured result")
                history.append({**pending, **event})
                pending = None
    return history, pending


def append(log, event):
    log.write(json.dumps(event, separators=(",", ":")) + "\n")
    log.flush()


def collect(args, out, identifier, specs):
    journal = out / "journal.jsonl"
    old, partial = replayed(journal)
    if (old or partial) and not args.resume:
        raise ValueError("Use --resume for the same machine and input snapshot")
    with journal.open("a") as log:
        if partial is not None:
            # Never draw another bit or retime a block interrupted in mid-flight.
            append(log, {"interrupted": True})
            old.append({**partial, "interrupted": True})
        count = 0
        launches = 0
        start = time.monotonic()
        for num, job in enumerate(schedule()):
            item, sham, change = job
            path = args.data / item["file"] if item.get("file") else None

            def take(key, flip, change=change, path=path, item=item):
                nonlocal count, launches
                count += 1
                if count <= len(old):
                    return old[count - 1]
                event = {"key": key, "bit": secrets.randbits(1) if flip else None}
                append(log, event)
                values = []
                for arm in key[-1][::-1] if event["bit"] else key[-1]:
                    version = mapping(key[4], key[5], arm, change)
                    result = invoke(args.cache, path, version)
                    values.append({"arm": arm, "version": version, **result})
                    launches += 1
                    if launches % 100 == 0:
                        print(
                            "launch",
                            launches,
                            count,
                            key[:2],
                            key[4:6],
                            round(time.monotonic() - start, 1),
                            flush=True,
                        )
                    if (
                        duration(
                            result, version, specs[key[1]], identifier["modules"], item["sha256"]
                        )
                        is None
                    ):
                        break
                append(log, {"values": values})
                return {**event, "values": values}

            trial, _ = episode(num, job, specs, identifier["modules"], take)
            print(
                "complete",
                num + 1,
                "of 192",
                item["name"],
                "control" if sham else "changed",
                trial.failure if trial else "excluded",
                count,
                launches,
                round(time.monotonic() - start, 1),
                flush=True,
            )
        if count < len(old):
            raise ValueError("Unconsumed log")
    history, partial = replayed(journal)
    if partial or count != len(history):
        raise ValueError("Record gap")
    with (
        (out / ARCHIVE).open("xb") as f,
        gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as archive,
    ):
        for block in history:
            archive.write(json.dumps(block, separators=(",", ":")).encode() + b"\n")


def run(args):
    out = args.out
    if (out / ARCHIVE).exists():
        raise ValueError("Completed archive already present")
    specs = json.loads((out / "inputs.json").read_text())
    if data.preflight(args.data, False) != specs:
        raise ValueError("Preflight differs")
    builds = json.loads((args.language / "build.json").read_text())
    inputs = json.loads((args.language / "inputs.json").read_text())
    build.verify(args.cache, inputs, builds)
    record = machine(args)
    if len(record["cpu"]) != 1:
        raise ValueError("Pin the trial to one CPU")
    if args.resume:
        if json.loads((out / "machine.json").read_text()) != record:
            raise ValueError("Runtime differs")
    else:
        data.save(out / "machine.json", record)
    collect(args, out, record, specs)
    print("Verified", sum(1 for _ in stream(out, args.language)), "releases")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=data.OUT)
    cli.add_argument("--data", type=Path, default=data.GEMS)
    cli.add_argument("--cache", type=Path, default=Path("runs/language-bin"))
    cli.add_argument("--language", type=Path, default=Path("runs/language"))
    cli.add_argument("--resume", action="store_true")
    run(cli.parse_args())
