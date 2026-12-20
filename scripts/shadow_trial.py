"""Measure new matched old/live requests. No decision code or future detector input."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import random
import secrets
import time
import warnings
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from factorial import compare
from repeat_mixed import binding
from replay_functions import load, manifest
from replay_jobs import COUNTS, KEYS, execute, prepare
from threadpoolctl import threadpool_limits

from kernsight.pilot import Block

HERE = Path(__file__).resolve().parent
SEED = 6549283
ROOT = Path("runs/shadow")
ARMS = tuple(range(7))
WARM = 16
TICKETS = 3 + 29 + 20
LENGTH = 448


def schedule():
    gen = random.Random(SEED)
    triples = [(part, code) for part in combinations(KEYS, 3) for code in range(8)]
    gen.shuffle(triples)
    for index, (part, code) in enumerate(triples):
        names = list(part)
        gen.shuffle(names)
        reverse = sum(1 << names.index(k) for j, k in enumerate(part) if (code >> j) & 1)
        kind = ("forward", "single", "double", "sham")[code.bit_count()]
        old = gen.randrange(8) if kind == "sham" else reverse
        yield {
            "index": index,
            "keys": names,
            "counts": [COUNTS[k] for k in names],
            "kind": kind,
            "old": old,
            "installed": old if kind == "sham" else old ^ 7,
            "expected": 0 if kind == "sham" else reverse,
            "change": gen.randint(20, 28),
            "seed": gen.getrandbits(62),
        }


def plan(spec):
    g = random.Random(spec["seed"])

    # replay_jobs.prepare uses token, token+1 and token+2.
    def ticket():
        return g.getrandbits(60) * 4

    setup = [ticket() for _ in range(3)]
    reference = [ticket() for _ in range(WARM)]
    matched = [ticket() for _ in range(spec["change"] + 12 - WARM)]
    post = [[ticket(), g.sample(ARMS, len(ARMS))] for _ in range(TICKETS)]
    return setup, reference, matched, post


def census():
    specs = list(schedule())
    if len(specs) != LENGTH or Counter(s["kind"] for s in specs) != {
        "forward": 56,
        "single": 168,
        "double": 168,
        "sham": 56,
    }:
        raise ValueError("Unexpected release census")
    used = set()
    for spec in specs:
        setup, reference, matched, post = plan(spec)
        for token in (*setup, *reference, *matched, *(k for k, _ in post)):
            if (token % 4) or token in used:
                raise ValueError("Input generation streams overlap")
            used.add(token)
    return specs


def version():
    h = hashlib.sha256()
    for path in (
        Path(__file__),
        HERE / "repeat_mixed.py",
        HERE / "factorial.py",
        HERE / "replay_functions.py",
        HERE / "replay_jobs.py",
        HERE.parent / "manifests/functions.json",
    ):
        h.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def machine():
    return {
        "implementation": version(),
        "seed": SEED,
        "python": platform.python_version(),
        "system": platform.system(),
        "arch": platform.machine(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "cpus": sorted(os.sched_getaffinity(0)),
    }


def flips(specs):
    # Generate independently of all release, workload and benchmark-order choices.
    return [[secrets.randbits(1) for _ in plan(s)[2]] for s in specs]


def assignment(root, specs):
    info = json.loads((root / "machine.json").read_text())
    if info["implementation"] != version() or info["seed"] != SEED or len(info["cpus"]) != 1:
        raise ValueError("Unexpected driver or CPU count")
    path = root / "flips.json"
    if hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != info["assignment"]:
        raise ValueError("Changed monitored order")
    choices = json.loads(path.read_text())
    for spec, bits in zip(specs, choices, strict=True):
        if len(bits) != len(plan(spec)[2]) or any(
            type(x) is not int or x not in (0, 1) for x in bits
        ):
            raise ValueError("One coin per monitored pair required")
    return choices


def episode(spec, bits, functions):
    names, counts = spec["keys"], spec["counts"]
    old = binding(spec, spec["old"], functions)
    installed = binding(spec, spec["installed"], functions)
    if any((a is b) != (spec["kind"] == "sham") for a, b in zip(old, installed, strict=True)):
        raise ValueError("Unexpected bindings")
    variants = [tuple(old[j] if m & (1 << j) else installed[j] for j in range(3)) for m in ARMS]
    setup, reference, matched, post = plan(spec)
    for token in setup:
        execute(old, counts, prepare(names, token))
    warm = [execute(old, counts, prepare(names, token))[0] for token in reference]
    slots = []
    for t, (token, bit) in enumerate(zip(matched, bits, strict=True), WARM):
        active = old if t < spec["change"] else installed
        order = (active, old) if bit == 0 else (old, active)
        rows = [execute(table, counts, prepare(names, token)) for table in order]
        equal = compare(names, rows[0][1], rows[1][1])
        slots.append([token, bit, rows[0][0], rows[1][0], equal])
        del rows
    trials = []
    for token, order in post:
        shots = [None] * len(ARMS)
        for m in order:
            shots[m] = execute(variants[m], counts, prepare(names, token))
        elapsed, results = zip(*shots, strict=True)
        valid = [True, *(compare(names, results[0], v) for v in results[1:])]
        trials.append([token, order, elapsed, valid])
        del results, shots
    return {"spec": spec, "reference": warm, "slots": slots, "trials": trials}


def timings(ns):
    if len(ns) != 3 or any(type(t) is not int or t <= 0 for t in ns):
        raise ValueError("Need three positive integer timings")
    return tuple(ns)


def inspect(row, spec, bits):
    _, ref, paired, post = plan(spec)
    if row["spec"] != spec or len(row["reference"]) != len(ref):
        raise ValueError("Unexpected request or reference")
    reference = [timings(r) for r in row["reference"]]
    cases = []
    for actual, ticket, bit in zip(row["slots"], paired, bits, strict=True):
        t, b, x, y, ok = actual
        if (t, b) != (ticket, bit) or type(b) is not int or b not in (0, 1) or type(ok) is not bool:
            raise ValueError("Unmatched history")
        pair = (timings(x), timings(y))
        cases.append((pair[b], pair[1 - b], ok))
    blocks = []
    for actual, draw in zip(row["trials"], post, strict=True):
        token, order, elapsed, valid = actual
        if [token, order] != draw or len(elapsed) != 7 or len(valid) != 7:
            raise ValueError("Wrong binding order or incomplete table")
        blocks.append(
            Block(
                token, tuple(order), dict(enumerate(map(timings, elapsed))), dict(enumerate(valid))
            )
        )
    return reference, cases, blocks[:32], blocks[32:]


def stream(root):
    specs = census()
    choices = assignment(root, specs)
    with gzip.open(root / "releases.jsonl.gz", "rt", encoding="utf8") as f:
        for spec, bits, line in zip(specs, choices, f, strict=True):
            yield spec, inspect(json.loads(line), spec, bits)


def measure(root, data, resume):
    specs = census()
    info = machine()
    if len(info["cpus"]) != 1:
        raise ValueError("Pin one CPU for all releases")
    path = root / "releases.jsonl.gz"
    progress = root / "progress"
    marker = root / "machine.json"
    if path.exists():
        raise FileExistsError("Use --verify or a fresh output")
    if resume:
        if not progress.exists() or not marker.exists():
            raise ValueError("Missing resume information")
        prev = json.loads(marker.read_text())
        if prev != dict(info, assignment=prev["assignment"]):
            raise ValueError("Changed driver or machine")
    else:
        progress.mkdir(parents=True)
        orders = root / "flips.json"
        with orders.open("x") as f:
            json.dump(flips(specs), f)
            f.write("\n")
        info["assignment"] = hashlib.sha256(orders.read_bytes()).hexdigest()
        with marker.open("x") as f:
            json.dump(info, f, indent=2)
            f.write("\n")
    choices = assignment(root, specs)
    functions = {
        key: {tag: load(data, key, tag, v) for tag in ("base", "optimized")}
        for key, v in manifest().items()
    }
    start = time.perf_counter()
    pieces = []
    for spec, bits in zip(specs, choices, strict=True):
        dest = progress / f"{spec['index']:03}.json.gz"
        pieces.append(dest)
        if resume and dest.exists():
            with gzip.open(dest, "rt") as f:
                inspect(json.load(f), spec, bits)
            continue
        line = json.dumps(episode(spec, bits, functions), allow_nan=False, separators=(",", ":"))
        inspect(json.loads(line), spec, bits)
        tmp = dest.with_suffix(".partial")
        tmp.write_bytes(gzip.compress((line + "\n").encode(), mtime=0))
        tmp.replace(dest)
        print(
            "complete",
            spec["index"] + 1,
            "of",
            LENGTH,
            round(time.perf_counter() - start, 2),
            flush=True,
        )
    tmp = path.with_suffix(".partial")
    with tmp.open("wb") as out:
        for f in pieces:
            out.write(f.read_bytes())
    tmp.replace(path)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT)
    cli.add_argument("--data", type=Path, default=Path("data/gso"))
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    with warnings.catch_warnings(), threadpool_limits(limits=1):
        warnings.simplefilter("ignore", FutureWarning)
        if not args.verify:
            measure(args.out, args.data, args.resume)
        print("Verified", sum(1 for _ in stream(args.out)), "releases")
