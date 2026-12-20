"""Run DBRegress primary and control streams and every buildable intervention in matched blocks."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import platform
import random
import shutil
import subprocess
import time
from decimal import Decimal
from pathlib import Path

import dbregress_build as native
import dbregress_data as data

SEED = 51266822
CHANGE = 23
PHASES = {"pilot": 3, "confirm": 26, "assess": 20}


def roster(root):
    specs = json.loads((root / "sources.json").read_text())
    design = json.loads((root / "build.json").read_text())
    data.validate(specs)
    rows = []
    for spec, build in zip(specs, design["cases"], strict=True):
        if build["name"] != spec["name"]:
            raise ValueError("Inconsistent source and build roster")
        ready = {}
        for r in build["builds"]:
            if r["key"] in ready or r["input"] != data.signature(spec):
                raise ValueError("Wrong input for driver")
            ready[r["key"]] = r
        observed = []

        def replay(role, units, ready=ready, observed=observed):
            key = role if not units else "r-" + "-".join(map(str, units))
            entry = ready[key]
            if entry["role"] != role or entry["units"] != list(units):
                raise ValueError("Wrong unit list")
            if key not in observed:
                observed.append(key)
            return entry

        for rev in data.BOUNDARY:
            if not replay(rev, ())["ok"]:
                raise ValueError("Missing boundary binary")
        groups, keys = native.choose(len(spec["units"]), lambda u: replay("candidate", u))
        if (
            groups != build["groups"]
            or observed != list(ready)
            or {**{rev: rev for rev in data.BOUNDARY}, **keys} != build["versions"]
        ):
            raise ValueError("Buildability rule changed")
        rows.append((spec, build))
    random.Random(f"{SEED}/cases").shuffle(rows)
    return rows


def identity(root):
    inputs = [
        Path(__file__),
        Path(native.__file__),
        Path(data.__file__),
        root / "sources.json",
        root / "build.json",
        data.MANIFEST,
    ]
    return {
        "seed": SEED,
        "system": platform.system(),
        "machine": platform.machine(),
        "kernel": platform.release(),
        "affinity": sorted(os.sched_getaffinity(0)),
        "python": platform.python_version(),
        "binary": platform.libc_ver()[1],
        "hashes": {f.name: data.digest(f.read_bytes()) for f in inputs},
    }


def check(directory, spec, build):
    for account in build["builds"]:
        if account["ok"]:
            binary = directory / account["key"]
            if (
                binary.is_symlink()
                or data.digest(binary.read_bytes()) != account["artifacts"]["runner"]
            ):
                raise ValueError("Binary changed since compilation")
    for k in ("setup", *data.STAGES):
        if data.digest((directory / k).read_bytes()) != spec["fixtures"][k]:
            raise ValueError("Changed workload")


def specs(spec, build):
    name = spec["name"]
    keys = list(data.BOUNDARY) + [str(i) for i in range(1, 1 << len(build["groups"]))]

    def block(phase, index, order):
        tag = f"{SEED}/{name}/{phase}/{index}"
        stages = list(data.STAGES)
        random.Random(tag + "/stage").shuffle(stages)
        arms = list(order)
        if phase != "preflight":
            random.Random(tag + "/versions").shuffle(arms)
        for arm in arms:
            for stage in stages:
                yield [name, phase, index, arm, stage]

    yield from block("preflight", 0, keys)
    for i in range(CHANGE):
        yield from block("reference", i, ["base"])
    for i in range(12):
        yield from block("monitor", i, ["candidate", "base"])
    for phase, n in PHASES.items():
        for i in range(n):
            yield from block(phase, i, keys if phase == "assess" else ["candidate", *keys[3:]])


def launch(directory, spec, binary, stage):
    cmd = [
        *native.isolate(),
        "--ro-bind",
        directory,
        "/task",
        "--chdir",
        "/task",
        "--",
        "./" + binary,
        "setup",
        stage,
        str(spec["repeats"]),
    ]
    t = time.perf_counter_ns()
    try:
        p = subprocess.run(
            cmd, env=native.variables(), capture_output=True, check=False, timeout=spec["timeout"]
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "wall": time.perf_counter_ns() - t}
    wall = time.perf_counter_ns() - t
    if p.returncode:
        if b"bwrap:" in p.stderr:
            raise RuntimeError(p.stderr[-350:])
        return {
            "status": "error",
            "wall": wall,
            "exit": p.returncode,
            "message": p.stderr.decode("utf8", "replace")[-450:],
        }
    raw = json.loads(p.stdout, parse_float=Decimal)
    stamp = raw.pop("seconds") * 10**9
    if int(stamp) != stamp or not 0 < stamp <= wall:
        raise ValueError("Bad process timer")
    return {"wall": wall, "time": int(stamp), "status": "ok", **raw}


def valid(spec, stage, r):
    """Driver output must satisfy the published expectations even on the installed version."""
    if r["status"] == "error":
        if not r["exit"] or r["wall"] <= 0:
            raise ValueError("Bad process failure")
        return False
    if r["status"] == "timeout":
        if r["wall"] < spec["timeout"] * 10**9:
            raise ValueError("Truncated timeout")
        return False
    if r["status"] == "skipped":
        return False
    if (
        r["status"] != "ok"
        or type(r["time"]) is not int
        or not 0 < r["time"] <= r["wall"]
        or type(r["rows"]) is not int
        or not isinstance(r["digest"], str)
        or not r["digest"]
    ):
        raise ValueError("Invalid driver output")
    expected = spec["expected"].get(stage, spec["expected"])
    return all(r[k] == v for k, v in expected.items())


def output(r):
    if r["status"] != "ok":
        return None
    return r["rows"], r["digest"]


def observe(spec, build, capture):
    """Only a failed preflight or a crashed or timed-out binary can cancel later measurements."""
    groups = {}
    unavailable = set()
    for job in specs(spec, build):
        _name, phase, i, arm, stage = job
        skip = (
            "failed_preflight"
            if phase != "preflight" and not groups["preflight"][0]["candidate"]["valid"]
            else ("stopped_arm" if arm in unavailable else "")
        )
        value = capture(job, skip)
        if (value["status"] == "skipped") != bool(skip) or (
            skip and value != {"status": "skipped", "reason": skip}
        ):
            raise ValueError("Incorrect censoring")
        record = groups.setdefault(phase, {}).setdefault(i, {}).setdefault(arm, {})
        record[stage] = value
        if value["status"] in ("timeout", "error"):
            unavailable.add(arm)
        if not all(k in record for k in data.STAGES):
            continue
        checks = [valid(spec, k, record[k]) for k in data.STAGES]
        record["valid"] = all(checks)
        if phase == "preflight" and set(groups[phase][i]) == set(build["versions"]):
            batch = groups[phase][i]
            for role, test in batch.items():
                test["valid"] &= all(
                    output(test[k]) == output(batch["candidate"][k]) for k in data.STAGES
                )
                if not test["valid"]:
                    unavailable.add(role)
    return groups


def read_archived(root):
    machine = json.loads((root / "machine.json").read_text())
    for key in ("sources.json", "build.json"):
        if machine["hashes"][key] != data.digest((root / key).read_bytes()):
            raise ValueError("Changed input archive")
    with gzip.open(root / "launches.jsonl.gz", "rt") as f:

        def capture(job, skip):
            event = json.loads(next(f))
            if event["job"] != job:
                raise ValueError("Unexpected release, phase, arm or stage")
            return event["result"]

        for spec, build in roster(root):
            yield spec, build, observe(spec, build, capture)
        if next(f, None) is not None:
            raise ValueError("Excess launches")


def collect(args):
    root = args.out
    if (root / "launches.jsonl.gz").exists():
        raise FileExistsError("Completed archive")
    if len(os.sched_getaffinity(0)) != 1:
        raise ValueError("Use one CPU")
    name = root / "launches.jsonl"
    if args.resume != name.exists():
        raise ValueError("Check --resume")
    data.save(root / "machine.json", identity(root))
    history = list(map(json.loads, name.read_text().splitlines())) if args.resume else []
    start = time.monotonic()
    count = 0
    with name.open("a") as log:

        def capture(job, skip):
            nonlocal count
            count += 1
            if count <= len(history):
                prior = history[count - 1]
                if prior["job"] != job:
                    raise ValueError("Changed launch order")
                return prior["result"]
            value = (
                {"status": "skipped", "reason": skip}
                if skip
                else launch(base, spec, build["versions"][job[3]], job[4])
            )
            log.write(
                json.dumps({"job": job, "result": value}, allow_nan=False, separators=(",", ":"))
                + "\n"
            )
            log.flush()
            os.fsync(log.fileno())
            if count % 100 == 0:
                print(count, *job, round(time.monotonic() - start, 2), flush=True)
            return value

        for spec, build in roster(root):
            base = (args.cache / spec["name"]).resolve()
            check(base, spec, build)
            groups = observe(spec, build, capture)
            print(
                "complete",
                spec["name"],
                count,
                sum(r["valid"] for r in groups["preflight"][0].values()),
                round(time.monotonic() - start, 2),
                flush=True,
            )
        if count < len(history):
            raise ValueError("Longer previous log")
    tmp = root / "launches.partial"
    with (
        name.open("rb") as src,
        tmp.open("wb") as dst,
        gzip.GzipFile(fileobj=dst, mode="wb", mtime=0) as zipped,
    ):
        shutil.copyfileobj(src, zipped)
    tmp.rename(root / "launches.jsonl.gz")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    native.options(cli)
    cli.add_argument("--resume", action="store_true")
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    if args.check:
        for spec, build in roster(args.out):
            check(args.cache / spec["name"], spec, build)
        return
    collect(args)


if __name__ == "__main__":
    main()
