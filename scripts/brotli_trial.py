"""Measure exact local dispatch and complete shadow blocks across native upgrades."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import random
import time
from collections import Counter
from pathlib import Path

import brotli_data as data
import brotli_worker as worker

from kernsight import graded_dispatch, grades, pilot, resources, transaction

SEED = 983541
SWITCH = 24
RANK = (0, 1, 2)
SHADOW = 29
HELD = 20
ROOT = Path("runs/brotli")
ORDER = tuple(range(8))


def revision():
    h = hashlib.sha256(data.identifier().encode())
    for path in (
        __file__,
        worker.__file__,
        pilot.__file__,
        grades.__file__,
        graded_dispatch.__file__,
        resources.__file__,
        transaction.__file__,
    ):
        h.update(Path(path).read_bytes())
    return h.hexdigest()


def grid():
    return tuple((q, w) for q in range(12) for w in range(10, 25))


def orientations():
    configs = grid()
    return [(a, b) for a in configs for b in configs if a[0] != b[0] and a[1] != b[1]]


def schedule():
    rng = random.Random(SEED)
    candidates = orientations()
    all_specs = []
    for interval, (prev, now) in enumerate(zip(data.RELEASES[:-1], data.RELEASES[1:], strict=True)):
        chosen = rng.sample(candidates, 24)
        for j, (a, b) in enumerate(chosen + chosen[:4]):
            sham = j >= 24
            all_specs.append(
                {
                    "interval": interval,
                    "sham": sham,
                    "old": [prev, *a],
                    "new": [prev, *a] if sham else [now, *b],
                    "seed": rng.getrandbits(62),
                }
            )
    rng.shuffle(all_specs)
    if len({x["seed"] for x in all_specs}) != len(all_specs):
        raise ValueError("Repeated case seed")
    return [dict(spec, index=i) for i, spec in enumerate(all_specs)]


def streams(seed):
    rng = random.Random(seed)
    sizes = {
        "warm": 3,
        "trace": 36,
        "live": 29,
        "panel": 4,
        "shadow": SHADOW,
        "held": HELD,
        "checks": 4,
    }
    codes = {k: tuple(rng.getrandbits(62) for _ in range(n)) for k, n in sizes.items()}
    if len(set().union(*codes.values())) != sum(sizes.values()):
        raise ValueError("Duplicate token")
    return codes


def serial(row):
    return [row.token, [[m, *row.elapsed[m], row.valid[m]] for m in row.order]]


def decode(row):
    seed, tests = row
    order = tuple(x[0] for x in tests)
    elapsed = {m: (t, b) for m, t, b, _ in tests}
    valid = {m: v for m, _, _, v in tests}
    return pilot.Block(seed, order, elapsed, valid)


def outcome(x):
    return {
        "mask": x.nomination.mask,
        "held": x.held,
        "level": int(x.decision.claim),
        "status": x.reason,
        "executions": x.decision.executions,
        "planned": x.decision.full_cost,
        "hits": x.hits,
        "misses": list(x.misses),
        "joint": x.joint,
        "n": x.decision.horizon,
        "k": x.decision.threshold,
        "blocks": x.decision.blocks,
        "subset_blocks": x.decision.subset_blocks,
        "edge_calls": 2 * x.edges,
        "failed": list(x.failed),
    }


def binding(mask):
    return mask


def perform(spec, backend):
    codes = streams(spec["seed"])
    backend.configure(spec, codes["panel"])
    backend.activate(7)
    for seed in codes["warm"]:
        if backend.measure(seed, False)[1] != "ok":
            raise RuntimeError("Old program failed during warm-up")
    trace = []
    for j, token in enumerate(codes["trace"]):
        m = 7 if j < SWITCH else 0
        backend.activate(m)
        values, code = backend.measure(token, False)
        if backend.active != m or code != "ok":
            raise RuntimeError("Failed reference check")
        trace.append([token, m, *values])
    index, budget, cutoff = resources.onset([x[2] for x in trace])
    live = []
    action = None
    if index is not None and index >= SWITCH:
        chosen = graded_dispatch.transact(
            backend,
            0,
            binding,
            resources.EncodingTarget(budget),
            RANK,
            codes["live"],
            codes["panel"],
            record=lambda edge, row: live.append([edge, serial(row)]),
        )
        action = outcome(chosen)
    actual = backend.active
    if actual != (action["held"] if action is not None else 0):
        raise RuntimeError("Wrong final binding")
    backend.configure(spec, codes["checks"])

    def complete(key):
        return [
            serial(transaction.replay_block(backend, z, ORDER, binding, edge=key == "checks"))
            for z in codes[key]
        ]

    try:
        shadow = complete("shadow")
        held = complete("held")
        checks = complete("checks")
    finally:
        backend.activate(0)
    return {
        "spec": spec,
        "trace": trace,
        "index": index,
        "limit": budget,
        "cutoff": cutoff,
        "live": live,
        "decision": action,
        "active": actual,
        "shadow": shadow,
        "held": held,
        "checks": checks,
    }


def verify_order(row, token, arms):
    priority = lambda m: (random.Random(f"order:{token}:{m}").getrandbits(128), m)
    if row.token != token or row.order != tuple(sorted(arms, key=priority)):
        raise ValueError("Wrong order or token")


def inspect(doc, spec):
    if doc["spec"] != spec:
        raise ValueError("Wrong scheduled transition")
    codes = streams(spec["seed"])
    trace = doc["trace"]
    for i, (token, (seed, m, t, b)) in enumerate(zip(codes["trace"], trace, strict=True)):
        if seed != token or m != (7 if i < SWITCH else 0) or type(b) is not int or b <= 0:
            raise ValueError("Inconsistent alarm trace")
    index, limit, cutoff = resources.onset([r[2] for r in trace])
    if (index, limit, cutoff) != (doc["index"], doc["limit"], doc["cutoff"]):
        raise ValueError("Different detector or contract")
    event = index is not None and index >= SWITCH
    trial = None
    if event:
        if resources.onset([r[2] for r in trace[: index + 1]]) != (index, limit, cutoff):
            raise ValueError("An alarm used a future observation")
        entries = []
        for edge, t in doc["live"]:
            row = decode(t)
            verify_order(row, row.token, row.order)
            entries.append((edge, row))
        trial = graded_dispatch.replay(
            RANK, resources.EncodingTarget(limit), codes["live"], codes["panel"], entries
        )
        if (
            trial.total != sum(len(r.order) for e, r in entries)
            or trial.decision.executions > 73
            or trial.held != doc["active"]
            or outcome(trial) != doc["decision"]
        ):
            raise ValueError("Inconsistent decision transcript")
    elif doc["live"] or doc["decision"] is not None or doc["active"]:
        raise ValueError("Changed implementation without a trigger")

    def panel(key):
        rows = []
        for token, record in zip(codes[key], doc[key], strict=True):
            row = decode(record)
            verify_order(row, token, ORDER)
            rows.append(row)
        return rows

    shadow, held, checks = map(panel, ("shadow", "held", "checks"))
    return event, limit, trial, shadow, held, checks


def cost(doc):
    return 3 + len(doc["trace"]) + (SHADOW + HELD + 4) * 8 + sum(len(x[1]) for _, x in doc["live"])


def write(path, value):
    temp = path.with_suffix(".incomplete")
    raw = json.dumps(value, separators=(",", ":"), allow_nan=False) + "\n"
    temp.write_bytes(gzip.compress(raw.encode(), compresslevel=6, mtime=0))
    os.replace(temp, path)


def read(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def stream(out):
    info = read(out / "native.json.gz")
    if info["version"] != revision() or info["build"]["version"] != data.identifier():
        raise ValueError("Different experiment implementation")
    for doc, spec in zip(info["records"], schedule(), strict=True):
        yield doc, spec, inspect(doc, spec)


def check(out):
    stats = Counter()
    for doc, spec, (enabled, limit, trial, shadow, held, checks) in stream(out):
        stats.update(
            episodes=1,
            shams=int(spec["sham"]),
            enabled=int(enabled),
            total=cost(doc),
            retained=int(bool(doc["active"])),
            live=trial.total if trial else 0,
            losses=sum(not y for row in shadow + held + checks for y in row.valid.values()),
        )
    if stats["episodes"] != 420 or stats["shams"] != 60:
        raise ValueError("Missing transition")
    print(dict(stats))


def run(out, folder, resume):
    if (out / "native.json.gz").exists() or (out.exists() and not resume):
        raise FileExistsError("Use a fresh folder or resume an incomplete run")
    out.mkdir(exist_ok=True, parents=True)
    progress = out / "progress"
    progress.mkdir(exist_ok=True)
    backend = worker.Native(folder)
    version = revision()
    setup = {"version": version, "build": backend.plan}
    manifest = progress / "initial.json.gz"
    if manifest.exists():
        if read(manifest) != setup:
            raise ValueError("Changed build or protocol")
    else:
        write(manifest, setup)
    start = time.perf_counter()
    records = []
    for spec in schedule():
        path = progress / f"{spec['index']:03d}.json.gz"
        if path.exists():
            record = read(path)
            inspect(record, spec)
        else:
            record = perform(spec, backend)
            inspect(record, spec)
            write(path, record)
        records.append(record)
        print(
            "Completed", len(records), "of 420", round(time.perf_counter() - start, 1), flush=True
        )
    write(out / "native.json.gz", {**setup, "records": records})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--verify", action="store_true")
    group.add_argument("--local-build", type=Path)
    cli.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        run(args.out, args.local_build, args.resume)
    check(args.out)


if __name__ == "__main__":
    main()
