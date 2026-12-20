"""Collect isolated program launches for the nested path study. CPU only."""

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

import lookup_runtime as rt

HERE = Path(__file__).resolve().parent
ARCHIVE = "sessions.jsonl.gz"
SEED = 9478532
CHANGE = 21
PHASES = (("monitor", 33), ("pilot", 3), ("confirm", 16), ("assess", 20))


def signature():
    scripts = [HERE / n for n in ("fixture_child.py", "fixture_inputs.py", "report_data.py")]
    files = [*scripts, Path(rt.__file__), Path(__file__), rt.CHILD]
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def schedule():
    rng = random.Random(SEED)
    seeds = iter(rng.sample(range(2**31), 512))
    for phase in ("probe", "suite"):
        for session in range(2):
            seed = next(seeds)
            for role in rng.sample(rt.ALL, len(rt.ALL)):
                yield [phase, session, "", seed, role]
    for layout in rt.LAYOUTS:
        for phase, count in PHASES:
            for i in range(count):
                seed = next(seeds)
                if phase == "monitor":
                    roles = ["previous" if i < CHANGE else "installed"]
                else:
                    arm = rt.ALL if phase == "assess" else rt.FORWARD
                    roles = rng.sample(arm, len(arm))
                for role in roles:
                    yield [phase, i, layout, seed, role]


def machine(py, builds):
    return {
        "source": signature(),
        "version": py,
        "build": builds,
        "schedule": rt.sha(list(schedule())),
        "arch": platform.machine(),
        "system": platform.system(),
        "affinity": sorted(os.sched_getaffinity(0)),
    }


def read(out):
    meta = json.loads((out / "machine.json").read_text())
    if meta["source"] != signature() or meta["schedule"] != rt.sha(list(schedule())):
        raise ValueError("Unexpected recorder or schedule")
    rows = {}
    with gzip.open(out / ARCHIVE, "rt") as f:
        for spec, line in zip(schedule(), f, strict=True):
            row = json.loads(line)
            if row["spec"] != spec:
                raise ValueError("Different order, variant or request ticket")
            phase, i, layout, _, role = spec
            rows.setdefault((phase, layout, i), {})[role] = row["answer"]
    return meta, rows


def collect(out, py, code, source, info, resume):
    journal = out / "journal"
    record = out / "machine.json"
    if (out / ARCHIVE).exists():
        raise FileExistsError("Use an empty output directory")
    if resume:
        if json.loads(record.read_text()) != info:
            raise ValueError("Cannot mix executions")
    else:
        journal.mkdir(parents=True, exist_ok=False)
        record.write_text(json.dumps(info, indent=2) + "\n")
    paths = []
    start = time.perf_counter()
    for n, spec in enumerate(schedule()):
        path = journal / f"{n:04d}.json"
        paths.append(path)
        if path.is_file():
            if not resume or json.loads(path.read_text())["spec"] != spec:
                raise ValueError("Wrong checkpoint")
            continue
        phase, i, layout, seed, role = spec
        mode = phase if phase in ("probe", "suite") else "time"
        answer = rt.call(py, code, source, role, mode, layout, seed)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"spec": spec, "answer": answer}, allow_nan=False) + "\n")
        tmp.replace(path)
        if "failure" in answer:
            print(n, spec, answer, flush=True)
        if n < 32 or n % 10 == 0:
            print(n, phase, layout, i, round(time.perf_counter() - start, 1), flush=True)
    tmp = out / "sessions.tmp"
    with gzip.open(tmp, "wb") as f:
        for path in paths:
            f.write(path.read_bytes())
    tmp.replace(out / ARCHIVE)
    read(out)
    print(len(paths), "processes")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    rt.arguments(cli)
    cli.add_argument("--out", type=Path, default=Path("runs/lookup"))
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--verify-source", action="store_true")
    group.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    with rt.builds(args.data, args.reports) as (code, source, builds):
        if args.verify_source:
            meta, _ = read(args.out)
            if builds != meta["build"]:
                raise ValueError("Source reconstruction mismatch")
            print("Verified 8 builds and the installed test tree")
        else:
            python, version = rt.environment(args.envs)
            collect(args.out, python, code, source, machine(version, builds), args.resume)


if __name__ == "__main__":
    main()
