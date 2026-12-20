"""Fresh matched historical SQL requests for the recovery and retention challenge."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import platform
import shutil
import tempfile
from dataclasses import asdict
from pathlib import Path

import dbregress_build as native
import dbregress_data as data
import dbregress_trial as trial
import guarded_build as build

from kernsight import retention, sql_checks


def controls(args, builds, check):
    specs = build.roster(args.root)
    out = {}
    for name, (spec, log) in specs.items():
        new = (args.cache / name).resolve()
        previous = (args.original / name).resolve()
        if check:
            trial.check(previous, spec, log)
            for arm, row in builds[name].items():
                build.validate_entry(new / arm, row, build.source.GUARDS[name])
        arms = {}
        for arm in retention.VERSIONS[name]:
            if arm in builds[name]:
                path = new / (arm + ".bin")
                sha = builds[name][arm]["artifacts"]["runner"]
            else:
                key = log["versions"][arm]
                entry = next(v for v in log["builds"] if v["key"] == key)
                path = previous / key
                sha = entry["artifacts"]["runner"]
            arms[arm] = (path, sha)
        out[name] = (spec, arms)
    return out


def signatures(args, roster):
    return {
        "seed": retention.SEED,
        "sources": {
            f.name: data.digest(f.read_bytes())
            for f in (
                Path(__file__),
                Path(retention.__file__),
                Path(trial.__file__),
                Path(sql_checks.__file__),
                Path(native.__file__),
                args.out / "build.json",
            )
        },
        "binaries": {k: {arm: sha for arm, (_, sha) in v.items()} for k, (_, v) in roster.items()},
    }


def machine():
    return {
        "affinity": sorted(os.sched_getaffinity(0)),
        "kernel": platform.release(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "libc": list(platform.libc_ver()),
    }


def schedule():
    for name, phase, i, arms, ops in retention.requests():
        for arm in arms:
            for task in ops:
                key = [name, phase, i, arm, task.label, data.signature(asdict(task))]
                yield key, task


def results(args):
    roster = controls(args, build.check(args.root, args.out), False)
    recorded = json.loads((args.out / "machine.json").read_text())
    if recorded["inputs"] != signatures(args, roster) or len(recorded["machine"]["affinity"]) != 1:
        raise ValueError("Unknown source, binary or host binding")
    with gzip.open(args.out / "launches.jsonl.gz", "rt") as f:
        for (key, op), obs in zip(schedule(), map(json.loads, f), strict=True):
            if key != obs["job"]:
                raise ValueError("Wrong request or version")
            yield key, op, obs["result"]


def collect(args):
    roster = controls(args, build.check(args.root, args.out), True)
    journal = args.out / "launches.jsonl"
    archive = args.out / "launches.jsonl.gz"
    marker = args.out / "machine.json"
    if archive.exists() or not args.resume and (marker.exists() or journal.exists()):
        raise FileExistsError("Existing trial. Use --resume only on an interruption")
    if args.resume and not (journal.exists() and marker.exists()):
        raise ValueError("No complete input record")
    system = machine()
    if len(system["affinity"]) != 1:
        raise ValueError("Bind the trial to one logical CPU")
    data.save(marker, {"inputs": signatures(args, roster), "machine": system})
    previous = journal.read_text().splitlines() if journal.exists() else []
    if previous and not journal.read_bytes().endswith(b"\n"):
        raise ValueError("Incomplete entry, inspect journal")
    with tempfile.TemporaryDirectory(dir=args.cache) as tmp, journal.open("a") as f:
        directory = Path(tmp).resolve()
        for name, (_, versions) in roster.items():
            for arm, (path, sha) in versions.items():
                dest = directory / (name + "." + arm)
                shutil.copy2(path, dest)
                if data.digest(dest.read_bytes()) != sha:
                    raise ValueError("Different binary")
        for i, (key, op) in enumerate(schedule(), 1):
            if i <= len(previous):
                if json.loads(previous[i - 1])["job"] != key:
                    raise ValueError("Reordered trial")
                continue
            name, phase, request, arm, stage, _ = key
            spec = roster[name][0]
            (directory / "setup").write_text(op.setup)
            (directory / stage).write_text(op.query)
            r = trial.launch(directory, {**spec, "repeats": op.repeats}, name + "." + arm, stage)
            f.write(
                json.dumps({"job": key, "result": r}, allow_nan=False, separators=(",", ":")) + "\n"
            )
            f.flush()
            os.fsync(f.fileno())
            if i % 32 == 0:
                print(i, phase, request, flush=True)
        if len(previous) > i:
            raise ValueError("Unexpected tail")
    with archive.open("xb") as f:
        f.write(gzip.compress(journal.read_bytes(), mtime=0))
    print("launches", sum(1 for _ in results(args)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    build.options(cli)
    cli.add_argument("--resume", action="store_true")
    collect(cli.parse_args())
