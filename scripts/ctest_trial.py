"""Freeze two checked C++ builds and launch 16 references and 13 complete pairs once."""

from __future__ import annotations

import argparse
import json
import os
import platform
import secrets
import subprocess
import time
from pathlib import Path

if __package__:
    from . import ctest_build as build
    from . import ctest_worker as worker
else:
    import ctest_build as build
    import ctest_worker as worker

NREF = 16
BLOCKS = 13


def identity(r):
    if (
        not r["ok"]
        or r["code"] != 0
        or not r["roster"]
        or len(r["roster"]) != len(set(r["roster"]))
    ):
        raise ValueError("Need a complete and successful suite")
    if not 0 < r["test_ns"] <= r["suite_ns"]:
        raise ValueError("Need two resolved clocks")
    return sorted(r["roster"]), r["method"], r["label"], r["host"]


def freeze(work, folder, key, attempt):
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) != 1:
        raise ValueError("Use one pinned logical CPU")
    ids, checks = [], {}
    sources = worker.stamp()
    expected = build.CASES[build.KEYS.index(key)]
    for i, side in enumerate(build.SIDES):
        token = key + "-" + side
        record = folder / "preflight" / (token + "-" + attempt + ".json")
        meta = json.loads(record.read_bytes())
        p = work / token
        job = json.loads((p / "build.json").read_bytes())
        if (
            job != meta["build"]
            or not job["ok"]
            or job["token"] != token
            or job["source"] != expected[i + 1] + ".tar.gz"
        ):
            raise ValueError("Unverified build or revision")
        if sources != meta["sources"] or worker.executables(p / "build") != meta["executables"]:
            raise ValueError("The adapters or the executable files changed after preflight")
        row = meta["record"]
        if row["key"] != key or row["side"] != side or row["label"] != expected[-1]:
            raise ValueError("Wrong test")
        ids.append(identity(row))
        checks[side] = {"preflight": record.name, "sha256": build.digest(record)}
    if ids[0] != ids[1]:
        raise ValueError("Different test rosters or clock identities")
    return {
        "key": key,
        "bindings": checks,
        "sources": sources | {Path(__file__).name: build.digest(Path(__file__))},
        "cpu": cpus,
        "kernel": platform.release(),
        "machine": platform.machine(),
        "compiler": subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
        "cmake": build.digest(work / "cmake/bin/ctest"),
        "flags": build.variables(),
        "time_limit_s": worker.TIMEOUT,
        "n_ref": NREF,
        "n_pairs": BLOCKS,
        "identity": list(ids[0]),
        "started_ns": time.time_ns(),
    }


def emit(f, data):
    f.write(json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n")
    f.flush()
    os.fsync(f.fileno())


def conduct(header, f, call, draw):
    emit(f, header)
    for i in range(NREF + BLOCKS):
        phase, index = ("reference", i) if i < NREF else ("pair", i - NREF)
        bit = None if i < NREF else draw()
        if i >= NREF and (type(bit) is not int or bit not in (0, 1)):
            raise ValueError("One order assignment required per matched block")
        order = ["new"] if i < NREF else list(build.SIDES[:: (-1 if bit else 1)])
        emit(f, {"block": index, "phase": phase, "bit": bit, "order": order})
        for side in order:
            result = call(side)
            emit(f, result)
            print(
                header["key"],
                phase,
                index,
                side,
                result["ok"],
                round(result["wall_ns"] / 1e9, 3),
                flush=True,
            )
            if result["side"] != side or result["key"] != header["key"] or not result["ok"]:
                return False
            if list(identity(result)) != header["identity"]:
                return False
    return True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work", type=Path, default=Path("runs/ctest/build"))
    p.add_argument("--out", type=Path, default=Path("runs/ctest"))
    p.add_argument("--case", choices=build.KEYS, required=True)
    p.add_argument("--attempt", default="1")
    args = p.parse_args()
    if not args.attempt.isdecimal():
        p.error("Preflight attempt must be a natural number")
    header = freeze(args.work, args.out, args.case, args.attempt)
    with (args.out / (args.case + ".jsonl")).open("x") as f:
        ok = conduct(
            header, f, lambda s: worker.run(args.work, args.case, s), lambda: secrets.randbits(1)
        )
    if not ok:
        raise SystemExit("Incomplete trial, no restart")
    print("Completed", args.case, flush=True)


if __name__ == "__main__":
    main()
