"""Measure the predeclared ctypes and tarfile requests in independent sandbox processes."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import platform
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

import language_build as build
import language_child as child
import language_data as data

SEED = 802092357
TIMEOUT = 120
CHANGE = 23
PHASES = (("pilot", 3), ("confirm", 26), ("assess", 20))
ARITHMETIC = "ctypes"
PROCESS = Path(child.__file__).resolve()


def identity(root):
    records = (
        Path(__file__),
        PROCESS,
        Path(build.__file__),
        Path(data.__file__),
        data.MANIFEST,
        root / "inputs.json",
        root / "build.json",
    )
    return {
        "hashes": {p.name: data.sha(p.read_bytes()) for p in records},
        "host": build.host(),
        "python": sys.version,
        "cpu": sorted(os.sched_getaffinity(0)),
        "kernel": platform.release(),
        "seed": SEED,
        "timeout": TIMEOUT,
    }


def randomize(order, purpose):
    output = list(order)
    random.Random(f"{SEED}/{purpose}").shuffle(output)
    return output


def jobs(doc):
    data.validate(doc)
    for key in randomize(sorted([ARITHMETIC, *doc["inputs"]]), "jobs"):
        if key == ARITHMETIC:
            yield key, {"mode": key, "valid": True}
        else:
            yield key, doc["inputs"][key]


def targets(mode):
    """Select physical bindings. On tarfile, the reference is the full action itself."""
    if mode == ARITHMETIC:
        return {
            "base": "before",
            "candidate": "intro",
            "1": "repair",
            "later": "later",
            "restored": "restored",
        }
    return {"base": "7", "candidate": "0", **{str(i): str(i) for i in range(1, 8)}}


def physical(mode):
    return list(dict.fromkeys(targets(mode).values()))


def child_command(cache, info, arm):
    mode = info["mode"]
    if arm not in physical(mode):
        raise ValueError("Unknown binding")
    mounts = {"/probe.py": PROCESS}
    if mode == ARITHMETIC:
        role = arm
        module = None
    else:
        role = "tarnew"
        module = (cache / "tar" / arm).resolve()
        if "stream" in info:
            mounts["/streams"] = (cache / "streams" / info["stream"]).resolve()
    cmd, env = build.runtime((cache / "cpython" / role).resolve(), module, mounts)
    return [*cmd, "/probe.py"], env


def schedule(key, mode):
    ids = targets(mode)

    def block(phase, idx, arms):
        # Each block has a common stage order across all bindings.
        label = f"{key}/{phase}/{idx}"
        order = randomize([0, 1], "stages/" + label)
        for arm in randomize(arms, "bindings/" + label):
            yield [key, phase, idx, arm, order]

    yield from block("preflight", 0, physical(mode))
    for idx in range(CHANGE):
        yield from block("reference", idx, [ids["base"]])
    for idx in range(12):
        yield from block("monitor", idx, [ids["candidate"], ids["base"]])
    options = [v for k, v in ids.items() if k == "candidate" or k.isdecimal()]
    for phase, n in PHASES:
        choices = physical(mode) if phase == "assess" else options
        for idx in range(n):
            yield from block(phase, idx, choices)


def execute(cache, info, arm, order):
    cmd, env = child_command(cache, info, arm)
    stamp = time.monotonic()
    try:
        p = subprocess.run(
            [*cmd, info["mode"], "".join(map(str, order))],
            env=env,
            capture_output=True,
            check=False,
            timeout=TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "elapsed": time.monotonic() - stamp}
    cost = time.monotonic() - stamp
    if p.returncode:
        return {
            "status": "error",
            "code": p.returncode,
            "elapsed": cost,
            "diagnostic": p.stderr[-1500:].decode("utf8", "replace"),
        }
    return {"status": "ok", "elapsed": cost, "observed": json.loads(p.stdout)}


def valid(doc, info, arm, answer):
    if answer["status"] != "ok":
        return False
    rec = answer["observed"]
    if info["mode"] == ARITHMETIC:
        args = [-1023, 0, 1, 2, 3, 10, 1025]
        module = "ctypes"
        count = 1000000
        digest = data.sha(json.dumps([args, args], separators=(",", ":")).encode())
    else:
        module = doc["patches"]["tar"][arm]
        count = info["members"]
        digest = info["digest"]
    if (
        rec["module"] != module
        or len(rec["stages"]) != 2
        or type(rec["rss_kib"]) is not int
        or rec["rss_kib"] <= 0
    ):
        raise ValueError("Wrong interpreter or stage count")
    for stage in rec["stages"]:
        if type(stage["ns"]) is not int or stage["ns"] <= 0:
            raise ValueError("Invalid stage duration")
    return all(t["count"] == count and t["digest"] == digest for t in rec["stages"])


def observe(doc, key, info, capture):
    stopped = set()
    records = {}
    for job in schedule(key, info["mode"]):
        _, phase, idx, arm, _ = job
        reason = "input" if not info["valid"] else ("timeout" if arm in stopped else None)
        answer = capture(job, reason)
        tag = answer["status"]
        if reason:
            if answer != {"status": "skipped", "reason": reason}:
                raise ValueError("Missing or altered censoring")
        elif tag not in ("ok", "error", "timeout") or not answer["elapsed"] > 0:
            raise ValueError("Missing or invalid observation")
        if tag == "timeout":
            stopped.add(arm)
        ok = valid(doc, info, arm, answer)
        group = records.setdefault(phase, {}).setdefault(idx, {})
        if arm in group:
            raise ValueError("Repeated physical binding")
        group[arm] = {**answer, "valid": ok}
    return records


def check_stream(cache, info):
    if info.get("stream"):
        base = cache / "streams" / info["stream"]
        for name in ("gzip", "raw"):
            if data.sha((base / name).read_bytes()) != info[name]:
                raise ValueError("Stream changed")


def read(root):
    doc = json.loads((root / "inputs.json").read_text())
    audit = json.loads((root / "machine.json").read_text())
    expected = [
        Path(__file__),
        PROCESS,
        Path(data.__file__),
        Path(build.__file__),
        data.MANIFEST,
        root / "inputs.json",
        root / "build.json",
    ]
    if (
        audit["hashes"] != {p.name: data.sha(p.read_bytes()) for p in expected}
        or len(audit["cpu"]) != 1
        or audit["seed"] != SEED
        or audit["timeout"] != TIMEOUT
    ):
        raise ValueError("Changed runtime, sources or schedule")
    with gzip.open(root / "launches.jsonl.gz", "rt") as f:

        def capture(job, _):
            record = json.loads(next(f))
            if record["job"] != job:
                raise ValueError("Changed binding order")
            return record["result"]

        for key, info in jobs(doc):
            yield key, info, observe(doc, key, info, capture)
        if next(f, None) is not None:
            raise ValueError("Extra observations")


def collect(args):
    root = args.out
    if len(os.sched_getaffinity(0)) != 1:
        raise ValueError("Select one logical CPU")
    dest = root / "launches.jsonl.gz"
    name = root / "launches.jsonl"
    if dest.exists() or args.resume != name.exists():
        raise ValueError("Check run path or --resume")
    doc = json.loads((root / "inputs.json").read_text())
    builds = json.loads((root / "build.json").read_text())
    build.verify(args.cache, doc, builds)
    data.save(root / "machine.json", identity(root))
    prior = list(map(json.loads, name.read_text().splitlines())) if args.resume else []
    count = 0
    start = time.monotonic()
    with name.open("a") as log:

        def capture(job, reason):
            nonlocal count
            count += 1
            if count <= len(prior):
                if prior[count - 1]["job"] != job:
                    raise ValueError("Unexpected previous schedule")
                return prior[count - 1]["result"]
            value = (
                {"status": "skipped", "reason": reason}
                if reason
                else execute(args.cache, info, job[3], job[4])
            )
            log.write(
                json.dumps({"job": job, "result": value}, allow_nan=False, separators=(",", ":"))
                + "\n"
            )
            log.flush()
            os.fsync(log.fileno())
            if count % 100 == 0 or value["status"] in ("error", "timeout"):
                print(
                    count,
                    *job,
                    value.get("diagnostic", "")[-120:],
                    round(time.monotonic() - start, 1),
                    flush=True,
                )
            return value

        for key, info in jobs(doc):
            check_stream(args.cache, info)
            records = observe(doc, key, info, capture)
            print(
                key,
                count,
                sum(t["valid"] for t in records["preflight"][0].values()),
                round(time.monotonic() - start, 1),
                flush=True,
            )
        if count < len(prior):
            raise ValueError("Previous history too long")
    staging = root / "launches.partial"
    with (
        name.open("rb") as src,
        staging.open("wb") as out,
        gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as f,
    ):
        shutil.copyfileobj(src, f)
    staging.replace(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    data.options(parser)
    parser.add_argument("--resume", action="store_true")
    collect(parser.parse_args())


if __name__ == "__main__":
    main()
