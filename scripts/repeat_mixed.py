"""Measure new mixed releases under two workload profiles. See docs/replication.md."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import random
import time
import warnings
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from factorial import compare
from replay_functions import load, manifest
from replay_jobs import COUNTS, KEYS, execute, prepare
from threadpoolctl import threadpool_limits

from kernsight.jobs import Observation
from kernsight.pilot import Block

SEED = 31562894
PROFILES = ("original", "one")
ARMS = tuple(range(7))
ROOT = Path("runs/replication")
HERE = Path(__file__).resolve().parent


def schedule():
    gen = random.Random(SEED)
    trials = [
        (triple, mask, profile)
        for triple in combinations(KEYS, 3)
        for mask in range(8)
        for profile in PROFILES
    ]
    gen.shuffle(trials)
    for index, (keys, mask, profile) in enumerate(trials):
        names = list(keys)
        gen.shuffle(names)
        kind = ("forward", "single", "double", "sham")[mask.bit_count()]
        reversal = sum(1 << names.index(k) for j, k in enumerate(keys) if (mask >> j) & 1)
        old = gen.randrange(8) if kind == "sham" else reversal
        yield {
            "index": index,
            "profile": profile,
            "keys": names,
            "counts": [COUNTS[k] if profile == "original" else 1 for k in names],
            "kind": kind,
            "old": old,
            "installed": old if kind == "sham" else 7 ^ old,
            "expected": reversal if kind != "sham" else 0,
            "change": gen.randint(20, 28),
            "seed": gen.getrandbits(62),
        }


def plan(spec):
    gen = random.Random(spec["seed"])
    warm = tuple(gen.getrandbits(62) for _ in range(3))
    prefix = tuple(gen.getrandbits(62) for _ in range(spec["change"] + 12))
    blocks = [(gen.getrandbits(62), gen.sample(ARMS, len(ARMS))) for _ in range(50)]
    return warm, prefix, blocks


def census():
    specs = list(schedule())
    if len(specs) != 896 or len({s["seed"] for s in specs}) != 896:
        raise ValueError("Expected a full replication")
    used = set()
    for spec in specs:
        warm, prefix, blocks = plan(spec)
        tickets = (*warm, *prefix, *(k for k, _ in blocks))
        if len(set(tickets)) != len(tickets) or used.intersection(tickets):
            raise ValueError("Repeated input seed")
        used.update(tickets)
    return specs


def version():
    files = [
        HERE / x
        for x in ("repeat_mixed.py", "factorial.py", "replay_functions.py", "replay_jobs.py")
    ] + [HERE.parent / "manifests/functions.json"]
    h = hashlib.sha256()
    for f in files:
        h.update(f.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def machine():
    return {
        "python": platform.python_version(),
        "system": platform.system(),
        "arch": platform.machine(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "cpus": sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
        "implementation": version(),
    }


def binding(spec, code, functions):
    return tuple(
        functions[k]["optimized" if code & (1 << i) else "base"] for i, k in enumerate(spec["keys"])
    )


def episode(spec, functions):
    names = spec["keys"]
    counts = spec["counts"]
    old = binding(spec, spec["old"], functions)
    now = binding(spec, spec["installed"], functions)
    arms = [tuple(old[i] if m & (1 << i) else now[i] for i in range(3)) for m in ARMS]
    if any((a is b) != (spec["kind"] == "sham") for a, b in zip(old, now, strict=True)):
        raise ValueError("Wrong number of changed slots")
    warm, prefix, draws = plan(spec)
    for ticket in warm:
        execute(old, counts, prepare(names, ticket))
    trace = []
    for t, ticket in enumerate(prefix):
        active = now if t >= spec["change"] else old
        trace.append(execute(active, counts, prepare(names, ticket))[0])
    trials = []
    for token, order in draws:
        measurements = [None] * len(ARMS)
        for m in order:
            measurements[m] = execute(arms[m], counts, prepare(names, token))
        elapsed, outputs = zip(*measurements, strict=True)
        valid = [True, *(compare(names, outputs[0], x) for x in outputs[1:])]
        trials.append([token, order, elapsed, valid])
        del measurements, outputs
    return {"spec": spec, "trace": trace, "trials": trials}


def inspect(doc, spec):
    _, prefix, draws = plan(spec)
    if doc["spec"] != spec or len(prefix) != len(doc["trace"]):
        raise ValueError("Wrong release or cutoff")
    if any(len(x) != 3 or any(type(t) is not int or t <= 0 for t in x) for x in doc["trace"]):
        raise ValueError("Invalid prefix cost")
    trace = [Observation(tuple(x), tuple(spec["counts"])) for x in doc["trace"]]
    rows = []
    for (seed, order), (token, actual, elapsed, valid) in zip(draws, doc["trials"], strict=True):
        if (seed, order) != (token, actual) or any(len(x) != 3 for x in elapsed):
            raise ValueError("Invalid trial or matching order")
        rows.append(
            Block(token, tuple(order), dict(enumerate(map(tuple, elapsed))), dict(enumerate(valid)))
        )
    return trace, rows[:30], rows[30:]


def stream(root):
    meta = json.loads((root / "machine.json").read_text())
    if meta["implementation"] != version():
        raise ValueError("Measurement driver changed")
    with gzip.open(root / "replication.jsonl.gz", "rt", encoding="utf8") as f:
        for spec, line in zip(census(), f, strict=True):
            yield spec, inspect(json.loads(line), spec)


def measure(root, data, resume):
    specs = census()
    progress = root / "progress"
    path = root / "replication.jsonl.gz"
    marker = root / "machine.json"
    if path.exists():
        raise FileExistsError("Use --verify or a fresh destination")
    if progress.exists():
        if not resume or json.loads(marker.read_text()) != machine():
            raise ValueError("Resume only the original schedule on the same host")
    else:
        progress.mkdir(parents=True)
        with marker.open("x") as f:
            json.dump(machine(), f, indent=2)
            f.write("\n")
    functions = {
        k: {tag: load(data, k, tag, v) for tag in ("base", "optimized")}
        for k, v in manifest().items()
    }
    start = time.perf_counter()
    pieces = []
    for spec in specs:
        i = spec["index"]
        dest = progress / f"{i:03}.json.gz"
        pieces.append(dest)
        if resume and dest.is_file():
            with gzip.open(dest, "rt", encoding="utf8") as f:
                inspect(json.load(f), spec)
            continue
        doc = episode(spec, functions)
        line = json.dumps(doc, separators=(",", ":"), allow_nan=False)
        inspect(json.loads(line), spec)
        tmp = dest.with_suffix(".partial")
        with gzip.open(tmp, "wt", encoding="utf8") as f:
            f.write(line + "\n")
        tmp.replace(dest)
        print(
            "completed", i + 1, "of", len(specs), round(time.perf_counter() - start, 1), flush=True
        )
    partial = path.with_suffix(".partial")
    with partial.open("wb") as f:
        for piece in pieces:
            f.write(piece.read_bytes())
    partial.rename(path)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT)
    cli.add_argument("--data", type=Path, default=Path("data/gso"))
    switches = cli.add_mutually_exclusive_group()
    switches.add_argument("--verify", action="store_true")
    switches.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    with warnings.catch_warnings(), threadpool_limits(limits=1):
        warnings.simplefilter("ignore", FutureWarning)
        if not args.verify:
            measure(args.out, args.data, args.resume)
        print("Verified", sum(1 for _ in stream(args.out)), "records")


if __name__ == "__main__":
    main()
