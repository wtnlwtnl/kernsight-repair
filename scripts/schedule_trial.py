"""Replicate grouping at equal work with all 579 frozen Sakila recommendations."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import sqlite3
import time
from pathlib import Path

import catalog_trial as cat
import path_trial as source
from package_data import obtain

from kernsight import pilot
from kernsight import sakila as db

SEED = 91750361
N = 64
TOTAL = 579
ARCHIVE = "schedules.jsonl.gz"
DEDICATED = ("dedicated", "replicate")
GROUPED = {"full1": 1, "full2": 2, "full4": 4, "full8": 8, "small1": 1, "small8": 8}
PERIODS = (*DEDICATED, *GROUPED)


def version():
    return {
        **source.version(),
        Path(__file__).name: hashlib.sha256(
            Path(__file__).read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest(),
    }


def rng(case, purpose):
    return random.Random(f"{SEED}/{case['index']}/{purpose}")


def inputs(case):
    g = rng(case, "inputs")
    return tuple(2**64 + g.getrandbits(64) for _ in range(N))


def common(case):
    return (0, *pilot.subsets(case["arm"]))


def positions(case):
    a = list(PERIODS)
    rng(case, "assignment").shuffle(a)
    return a


def cohort(paths):
    """Replay only original choices to select cases. Never filter on an assessment."""
    chosen = []
    for spec, doc, _, guard, parts in source.stream(paths):
        chart, action = parts[:2]
        if spec["hot"] or spec["sham"] or not action or not action.retained:
            continue
        if not guard[action.retained] or doc["final"][0] != action.retained:
            raise ValueError("Behavior veto or observed endpoint mismatch")
        chosen.append(
            {
                **spec,
                "limits": list(chart.limits),
                "arm": action.retained,
                "statement": action.level,
            }
        )
    random.Random(SEED).shuffle(chosen)
    tokens = {ticket for c in chosen for ticket in inputs(c)}
    if (
        len(chosen) != TOTAL
        or len(tokens) != N * TOTAL
        or sum(c["statement"] >= 501 for c in chosen) != 142
    ):
        raise ValueError("Sakila cohort changed")
    return chosen


def calls(case, period):
    """Changing group size preserves the complete permutation for each request."""
    small = common(case)
    if period in DEDICATED:
        masks = list(small)
        rng(case, period).shuffle(masks)
        for m in masks:
            for j in range(N):
                yield j, m
        return
    if period not in GROUPED:
        raise ValueError("Unknown period")
    order = rng(case, "permutations")
    size = GROUPED[period]
    for block in range(0, N, 8):
        masks = list(source.domain(case))
        order.shuffle(masks)
        if period.startswith("small"):
            masks = [m for m in masks if m in small]
        for offset in range(block, block + 8, size):
            for m in masks:
                for j in range(offset, offset + size):
                    yield j, m


def period(store, case, name, tokens):
    jobs = [db.Request(store, t) for t in tokens]
    needed = common(case)
    schedule = list(calls(case, name))
    errors = []
    active = [[] for _ in tokens]
    start = time.perf_counter_ns()
    for i, (j, m) in enumerate(schedule):
        elapsed, good = jobs[j].read(cat.assigned(case, m))
        if m in needed:
            active[j].append(list(elapsed))
        if not good:
            if not m:
                raise ValueError("Invalid installed output")
            errors.append(i)
    wall = time.perf_counter_ns() - start
    # Requests and intervention masks each fit in six bits.
    return {
        "name": name,
        "wall": wall,
        "order": [64 * j + m for j, m in schedule],
        "elapsed": active,
        "errors": errors,
    }


def execute(store, case):
    tokens = inputs(case)
    return {
        "case": case,
        "tokens": list(tokens),
        "periods": [period(store, case, name, tokens) for name in positions(case)],
    }


def parse(doc, case):
    if doc["case"] != case or doc["tokens"] != list(inputs(case)):
        raise ValueError("Altered case or tickets")
    needed = common(case)
    result = {}
    for name, row in zip(positions(case), doc["periods"], strict=True):
        schedule = list(calls(case, name))
        n = len(schedule)
        errors = row["errors"]
        if (
            row["name"] != name
            or type(row["wall"]) is not int
            or row["wall"] <= 0
            or row["order"] != [64 * j + m for j, m in schedule]
            or n != len(set(schedule))
            or n != N * (16 if name.startswith("full") else len(needed))
            or errors != sorted(set(errors))
            or any(type(i) is not int or not 0 <= i < n or not schedule[i][1] for i in errors)
        ):
            raise ValueError("Unexpected assignment, duration, order or invalid control")
        masks = [[] for _ in range(N)]
        invalid = [[] for _ in range(N)]
        for i, (j, m) in enumerate(schedule):
            if m in needed:
                masks[j].append(m)
                if i in errors:
                    invalid[j].append(m)
        blocks = []
        for t, ids, elapsed, failed in zip(
            doc["tokens"], masks, row["elapsed"], invalid, strict=True
        ):
            if set(ids) != set(needed):
                raise ValueError("Missing binding")
            blocks.append(source.decode([t, ids, elapsed, failed], needed))
        if sum(sum(x) for r in blocks for x in r.elapsed.values()) > row["wall"]:
            raise ValueError("Total elapsed job time exceeds period duration")
        result[name] = blocks
    return result


def stream(out, paths):
    meta = json.loads((out / "machine.json").read_text())
    old = json.loads((paths / "machine.json").read_text())
    if (
        meta["version"] != version()
        or meta["seed"] != SEED
        or meta["database"] != db.SHA
        or meta["smoke"] != old["smoke"]
        or meta["sqlite"] != old["sqlite"]
    ):
        raise ValueError("Source, behavior check or protocol mismatch")
    with gzip.open(out / ARCHIVE, "rt") as f:
        for c, line in zip(cohort(paths), f, strict=True):
            doc = json.loads(line)
            yield c, doc, parse(doc, c)


def measure(out, paths, data, resume, fetch):
    out.mkdir(parents=True, exist_ok=True)
    log = out / "journal"
    if (out / ARCHIVE).exists() or (log.exists() and not resume):
        raise FileExistsError("Choose a new directory or resume an unfinished trial")
    log.mkdir(exist_ok=True)
    old = json.loads((paths / "machine.json").read_text())
    if sqlite3.sqlite_version != old["sqlite"]:
        raise ValueError("Use the SQLite build from the original trial")
    cases = cohort(paths)
    file = obtain(data / db.FILE, db.URL, db.SHA, fetch)
    meta = out / "machine.json"
    with db.Store(file) as store:
        env = {
            **cat.metadata(),
            "database": db.SHA,
            "version": version(),
            "seed": SEED,
            "smoke": source.smoke(store),
        }
        if env["smoke"] != old["smoke"]:
            raise ValueError("Changed edge behavior")
        if meta.exists():
            if not resume or json.loads(meta.read_text()) != env:
                raise ValueError("Different environment or unexpected existing experiment")
        else:
            with meta.open("x") as f:
                json.dump(env, f, indent=2)
                f.write("\n")
        start = time.perf_counter()
        for i, c in enumerate(cases):
            path = log / f"{i:03}.json.gz"
            if path.exists():
                with gzip.open(path, "rt") as f:
                    parse(json.load(f), c)
                continue
            doc = execute(store, c)
            parse(doc, c)
            cat.save_chunk(path, [doc])
            print(i + 1, "of", len(cases), round(time.perf_counter() - start, 1), flush=True)

    def records():
        for i, c in enumerate(cases):
            with gzip.open(log / f"{i:03}.json.gz", "rt") as f:
                d = json.load(f)
            parse(d, c)
            yield d

    cat.save_chunk(out / ARCHIVE, records())


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/schedule"))
    cli.add_argument("--paths", type=Path, default=Path("results/paths"))
    cli.add_argument("--data", type=Path, default=Path("data/sakila"))
    cli.add_argument("--fetch", action="store_true")
    choice = cli.add_mutually_exclusive_group()
    choice.add_argument("--verify", action="store_true")
    choice.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        measure(args.out, args.paths, args.data, args.resume, args.fetch)
    print(
        "Verified",
        sum(1 for _ in stream(args.out, args.paths)),
        "measurements with eight schedules",
    )


if __name__ == "__main__":
    main()
