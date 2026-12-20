"""Measure the two old pair nominations on new processes, with independent package order."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import random
import time
from pathlib import Path

import fedora_study as initial
import fedora_trial as old

rt = old.rt
SEED = 94782023
N = 160
PRIOR = 16
PACKAGES = ("flake8-import-order", "keyrings-alt")
PHASES = ("confirm", "assess")
ARCHIVE = "launches.jsonl.gz"


def schedule():
    rng = random.Random(SEED)
    for phase in PHASES:
        for kind, n in (("baseline", PRIOR), ("paired", N)):
            for i in range(n):
                order = list(PACKAGES)
                rng.shuffle(order)
                for name in order:
                    arms = ["previous"] if kind == "baseline" else list(rt.ARMS)
                    if kind == "paired":
                        rng.shuffle(arms)
                    for arm in arms:
                        yield [phase, kind, i, name, arm]


def identity(fedora):
    paths = (
        Path(__file__),
        Path(old.__file__),
        Path(initial.__file__),
        fedora / old.QUALIFICATION,
        fedora / old.ARCHIVE,
        fedora / "study.json",
    )
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def selected(doc):
    pairs = sorted(
        k for k, v in doc["projects"].items() if (v.get("decision") or {}).get("mask") == 3
    )
    if tuple(pairs) != PACKAGES or any(doc["projects"][k]["confirmed"] for k in pairs):
        raise ValueError("Original pair nominees changed")
    return pairs


def panel(fedora, live, refresh):
    summary = initial.study(fedora, live, refresh)
    if summary != json.loads((fedora / "study.json").read_text()):
        raise ValueError("First campaign changed")
    selected(summary)
    owner, rows = old.qualification(fedora)
    expected = {
        r["name"]: rt.signature(r["records"]["installed"]) for r in rows if r["name"] in PACKAGES
    }
    return summary, owner["runtime"], expected


def clock():
    try:
        data = Path("/sys/fs/cgroup/cpu.stat").read_text()
        fields = {k: int(n) for k, n in (r.split() for r in data.splitlines())}
        return {k: fields[k] for k in ("nr_periods", "nr_throttled", "throttled_usec")}
    except (OSError, KeyError, ValueError):
        return None


def check(row, index, spec, expected):
    if row["index"] != index or row["spec"] != spec or row["start"] <= 0:
        raise ValueError("Wrong package or block order")
    _, _, _, name, _ = spec
    result = row["result"]
    ok = old.validate(result) and rt.signature(result) == expected[name] and old.duration(result)
    return ok


def host(fedora):
    affinity = sorted(os.sched_getaffinity(0))
    if len(affinity) != 1:
        raise ValueError("Use one logical CPU")
    return {
        "affinity": affinity,
        "sources": identity(fedora),
        "seed": SEED,
        "launches": len(list(schedule())),
    }


def archived(out, fedora, expected):
    info = json.loads((out / "machine.json").read_text())
    if (
        info["sources"] != identity(fedora)
        or len(info["affinity"]) != 1
        or info["seed"] != SEED
        or info["launches"] != len(list(schedule()))
    ):
        raise ValueError("Study changed")
    with gzip.open(out / ARCHIVE, "rt") as source:
        for index, (spec, row) in enumerate(zip(schedule(), map(json.loads, source), strict=True)):
            yield row, check(row, index, spec, expected)


def trial(args):
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    machine = out / "machine.json"
    pending = out / "pending.json"
    journal = out / "journal.jsonl"
    archive = out / ARCHIVE
    if (
        archive.exists()
        or pending.exists()
        or journal.exists() != args.resume
        or machine.exists() != args.resume
    ):
        raise ValueError(
            "Archive exists, interrupted launch pending, or incorrect continuation flag"
        )
    current = host(args.fedora)
    _, environment, expected = panel(args.fedora, args.live, args.refresh)
    with rt.setup(args) as (runner, runtime):
        if runtime != environment:
            raise ValueError("Different historical code, child runtime or packages")
        if args.resume:
            if current != json.loads(machine.read_text()):
                raise ValueError("Changed trial environment")
            previous = [json.loads(line) for line in journal.read_text().splitlines()]
            if len(previous) > current["launches"]:
                raise ValueError("Unexpected additional records")
        else:
            machine.write_text(json.dumps(current, indent=2) + "\n")
            previous = []
        start = time.monotonic()
        with journal.open("a") as f:
            for index, spec in enumerate(schedule()):
                if index < len(previous):
                    check(previous[index], index, spec, expected)
                    continue
                pending.write_text(json.dumps([index, spec]) + "\n")
                phase, _, i, name, arm = spec
                row = {"index": index, "spec": spec, "start": time.time_ns(), "before": clock()}
                row["result"] = runner.launch(name, arm)
                row["after"] = clock()
                old.write(f, row)
                pending.unlink()
                ok = check(row, index, spec, expected)
                if not ok or index % 20 == 0:
                    print(
                        index,
                        phase,
                        i,
                        name,
                        arm,
                        ok,
                        round(time.monotonic() - start, 1),
                        flush=True,
                    )
    temp = out / "launches.tmp"
    temp.write_bytes(gzip.compress(journal.read_bytes(), mtime=0))
    temp.replace(archive)
    print("Launches checked", sum(1 for _ in archived(out, args.fedora, expected)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    rt.arguments(parser)
    parser.set_defaults(out=Path("runs/downstream"))
    parser.add_argument("--fedora", type=Path, default=Path("results/fedora"))
    parser.add_argument("--refresh", type=Path, default=Path("results/refresh"))
    parser.add_argument("--resume", action="store_true")
    trial(parser.parse_args())


if __name__ == "__main__":
    main()
