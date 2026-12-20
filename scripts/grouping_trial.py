"""Randomize five matched measurement orders for the original 195 SQLite decisions."""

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
import context_trial as prior
from package_data import obtain

from kernsight import catalog as db

SEED = 80437313
SPAN = 8
PERIODS = ("dedicated", "small_i", "small_g", "full_i", "full_g")


def version(catalog):
    return {
        "context": prior.version(catalog),
        "protocol": SEED,
        "span": SPAN,
        "script": hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
    }


def generator(case, purpose):
    return random.Random(f"{SEED}/{case['index']}/{purpose}")


def inputs(case):
    rng = generator(case, "input")
    return tuple(2**64 + rng.getrandbits(64) for _ in range(prior.N))


def cohort(catalog):
    cases = prior.cohort(catalog)
    random.Random(SEED).shuffle(cases)
    tokens = {t for case in cases for t in inputs(case)}
    if len(tokens) != prior.N * prior.COUNT or min(tokens) < 2**64:
        raise ValueError("Expected disjoint new inputs")
    return cases


def positions(case):
    labels = list(PERIODS)
    generator(case, "assignment").shuffle(labels)
    return labels


def calls(case, name):
    """Emit actual input positions and masks as a single sequence."""
    if name not in PERIODS:
        raise ValueError("Unknown schedule")
    small = prior.common(case)
    if name == "dedicated":
        ids = list(small)
        generator(case, "dedicated").shuffle(ids)
        for m in ids:
            for j in range(prior.N):
                yield j, m
        return
    rng = generator(case, "order")
    for start in range(0, prior.N, SPAN):
        ids = list(cat.FULL)
        rng.shuffle(ids)
        if name.startswith("small"):
            ids = [m for m in ids if m in small]
        chosen = range(start, min(prior.N, start + SPAN))
        if name.endswith("_i"):
            for j in chosen:
                for m in ids:
                    yield j, m
        else:
            for m in ids:
                for j in chosen:
                    yield j, m


def period(case, store, name):
    tickets = inputs(case)
    queries = [db.Request(store, case["mode"], t) for t in tickets]
    active = prior.common(case)
    sequence = tuple(calls(case, name))
    observed = []
    answers = [[] for t in tickets]
    errors = []
    for j, m in sequence:
        elapsed, valid = queries[j].read(cat.assigned(case, m))
        observed.append([j, m])
        if m in active:
            answers[j].append(list(elapsed))
        if not valid:
            if m == 0:
                raise ValueError("Invalid control")
            errors.append([j, m])
    return {"name": name, "order": observed, "elapsed": answers, "errors": errors}


def execute(case, store):
    return {
        "case": case,
        "tokens": list(inputs(case)),
        "periods": [period(case, store, name) for name in positions(case)],
    }


def parse(doc, case):
    tokens = inputs(case)
    if doc["case"] != case or doc["tokens"] != list(tokens):
        raise ValueError("Different inputs or action")
    active = prior.common(case)
    trials = {}
    for name, entry in zip(positions(case), doc["periods"], strict=True):
        order = [tuple(x) for x in entry["order"]]
        errors = {tuple(x) for x in entry["errors"]}
        if (
            name != entry["name"]
            or tuple(order) != tuple(calls(case, name))
            or len(order) != len(set(order))
            or not errors <= set(order)
            or len(errors) != len(entry["errors"])
            or any(m == 0 for _, m in errors)
        ):
            raise ValueError("Unplanned order or error record")
        shared = [[] for _ in tokens]
        for j, m in order:
            if m in active:
                shared[j].append(m)
        if any(set(row) != set(active) for row in shared):
            raise ValueError("Incomplete common set")
        trials[name] = [
            cat.decode([t, shared[j], times, [m for m in shared[j] if (j, m) in errors]])
            for j, (t, times) in enumerate(zip(tokens, entry["elapsed"], strict=True))
        ]
    return trials


def stream(out, catalog):
    meta = json.loads((out / "machine.json").read_text())
    if meta["version"] != version(catalog):
        raise ValueError("Different source or design")
    with gzip.open(out / prior.ARCHIVE, "rt") as f:
        for case, line in zip(cohort(catalog), f, strict=True):
            doc = json.loads(line)
            yield case, doc, parse(doc, case)


def measure(out, catalog, data, resume, fetch):
    out.mkdir(parents=True, exist_ok=True)
    archive = out / prior.ARCHIVE
    pending = out / "journal"
    info = out / "machine.json"
    if archive.exists() or (pending.exists() and not resume):
        raise FileExistsError("Supply a new directory or resume a partial recording")
    pending.mkdir(exist_ok=True)
    meta = {**prior.details(catalog), "version": version(catalog)}
    if sqlite3.sqlite_version != json.loads((catalog / "machine.json").read_text())["sqlite"]:
        raise ValueError("Use same library as original experiment")
    if info.exists():
        if not resume or json.loads(info.read_text()) != meta:
            raise ValueError("Inconsistent environment")
    else:
        with info.open("x") as f:
            json.dump(meta, f, indent=2)
            f.write("\n")
    cases = cohort(catalog)
    source = obtain(data / db.FILE, db.URL, db.SHA, fetch)
    start = time.perf_counter()
    with db.Store(source) as store:
        if cat.smoke(store) != json.loads((catalog / "machine.json").read_text())["smoke"]:
            raise ValueError("Changed behavior on boundary panel")
        for i, case in enumerate(cases):
            p = pending / f"{i:03}.json.gz"
            if p.exists():
                with gzip.open(p, "rt") as f:
                    parse(json.load(f), case)
                continue
            doc = execute(case, store)
            parse(doc, case)
            cat.save_chunk(p, [doc])
            print(i + 1, "of", len(cases), round(time.perf_counter() - start, 1), flush=True)

    def records():
        for i, case in enumerate(cases):
            with gzip.open(pending / f"{i:03}.json.gz", "rt") as f:
                row = json.load(f)
            parse(row, case)
            yield row

    cat.save_chunk(archive, records())


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/grouping"))
    cli.add_argument("--catalog", type=Path, default=Path("results/catalog"))
    cli.add_argument("--data", type=Path, default=Path("data/retail"))
    cli.add_argument("--fetch", action="store_true")
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--verify", action="store_true")
    group.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        measure(args.out, args.catalog, args.data, args.resume, args.fetch)
    print("Checked", sum(1 for _ in stream(args.out, args.catalog)), "randomized schedules")


if __name__ == "__main__":
    main()
