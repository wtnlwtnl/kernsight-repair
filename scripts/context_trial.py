"""Measure two small periods and one complete period for each retained SQLite action."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import random
import sqlite3
import time
from pathlib import Path

import catalog_trial as ct
from package_data import obtain

from kernsight import catalog as db
from kernsight import pilot, ranges

SEED = 99261437
COUNT = 195
N = 128
ARCHIVE = "measurements.jsonl.gz"


def common(case):
    return (0, *pilot.subsets(case["arm"]))


def cohort(catalog):
    """Recover the complete fixed cohort and original target from the live transcripts."""
    items = []
    for spec, _, guard, (alarm, answer, _, held) in ct.stream(catalog):
        if not answer or not answer.retained:
            continue
        m = answer.retained
        if spec["sham"] or answer.errors or not guard[m]:
            raise ValueError("Unexpected original decision")
        geo = ranges.Geometry.from_target(alarm.target)
        previous = ranges.dense(geo, m, held, 51)
        items.append(
            {
                "index": spec["index"],
                "mode": spec["mode"],
                "old": spec["old"],
                "current": spec["current"],
                "arm": m,
                "statement": answer.level,
                "prior": previous,
                "limits": list(alarm.limits),
            }
        )
    counts = (
        len(items),
        sum(x["prior"] >= 0 for x in items),
        sum(x["statement"] >= 501 for x in items),
        sum(x["prior"] >= x["statement"] for x in items),
    )
    if counts != (COUNT, 190, 14, 179):
        raise ValueError(f"Different initial cohort {counts}")
    random.Random(SEED).shuffle(items)
    tokens = [t for case in items for t in inputs(case)]
    if len(set(tokens)) != len(items) * N or min(tokens) < 2**63:
        raise ValueError("Request identities overlap")
    return items


def rng(case, name):
    return random.Random(f"{SEED}/{name}/{case['index']}")


def inputs(case):
    # An explicit namespace disjoint from every original catalog ticket.
    generator = rng(case, "input")
    return tuple(2**63 + generator.getrandbits(63) for _ in range(N))


def large_period(case):
    return rng(case, "assignment").randrange(3)


def schedule(case):
    generator = rng(case, "order")
    active = set(common(case))
    complete = []
    small = []
    for t in inputs(case):
        order = list(ct.FULL)
        generator.shuffle(order)
        complete.append((t, order))
        small.append((t, [m for m in order if m in active]))
    return tuple(complete if j == large_period(case) else small for j in range(3))


def execute(store, case):
    """Build the same raw request in each period. Discard nonshared timing values."""
    shared = set(common(case))
    doc = {"case": case, "large": large_period(case), "periods": []}
    for plan in schedule(case):
        rows = []
        for token, order in plan:
            request = db.Request(store, case["mode"], token)
            errors = []
            common_times = []
            for m in order:
                ns, ok = request.read(ct.assigned(case, m))
                if not ok:
                    errors.append(m)
                    if m == 0:
                        raise ValueError(("Invalid installed answer", case["index"], token))
                if m in shared:
                    common_times.append(list(ns))
            rows.append([token, order, common_times, errors])
        doc["periods"].append(rows)
    return doc


def parse(doc, case):
    if doc["case"] != case or doc["large"] != large_period(case):
        raise ValueError("Changed cohort or assigned order")
    shared = set(common(case))
    periods = []
    for measured, expected in zip(doc["periods"], schedule(case), strict=True):
        rows = []
        for (t, order, ns, errors), (token, arms) in zip(measured, expected, strict=True):
            if (
                t != token
                or order != arms
                or len(errors) != len(set(errors))
                or not set(errors) <= set(arms)
                or 0 in errors
            ):
                raise ValueError("Changed input, verdict or ordering")
            keep = [m for m in order if m in shared]
            if len(keep) != len(shared):
                raise ValueError("Missing common arm")
            rows.append(ct.decode([t, keep, ns, [m for m in errors if m in shared]]))
        periods.append(rows)
    return periods


def digest(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for buf in iter(lambda: f.read(1 << 19), b""):
            h.update(buf)
        return h.hexdigest()


def version(catalog):
    return {
        "protocol": SEED,
        "n": N,
        "program": ct.version()
        | {
            Path(__file__).name: hashlib.sha256(
                Path(__file__).read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest()
        },
        "source": db.SHA,
        "earlier": {p.name: digest(p) for p in sorted(catalog.glob("records-*.jsonl.gz"))},
    }


def details(catalog):
    return {
        "version": version(catalog),
        "sqlite": sqlite3.sqlite_version,
        "cpu": sorted(os.sched_getaffinity(0)),
        "python": platform.python_version(),
        "system": platform.system(),
    }


def stream(out, catalog):
    meta = json.loads((out / "machine.json").read_text())
    if meta["version"] != version(catalog):
        raise ValueError("Different implementation, data or design")
    with gzip.open(out / ARCHIVE, "rt") as f:
        for case, line in zip(cohort(catalog), f, strict=True):
            doc = json.loads(line)
            yield case, doc, parse(doc, case)


def measure(out, catalog, data, resume, fetch):
    out.mkdir(parents=True, exist_ok=True)
    journal = out / "journal"
    info = out / "machine.json"
    if (out / ARCHIVE).exists() or (journal.exists() and not resume):
        raise FileExistsError("Choose a new folder or resume a partial study")
    journal.mkdir(exist_ok=True)
    meta = details(catalog)
    if json.loads((catalog / "machine.json").read_text())["sqlite"] != meta["sqlite"]:
        raise ValueError("Use the original SQLite version")
    if info.exists():
        if not resume or meta != json.loads(info.read_text()):
            raise ValueError("Different runtime")
    else:
        with info.open("x") as f:
            json.dump(meta, f, indent=2)
            f.write("\n")
    cases = cohort(catalog)
    source = obtain(data / db.FILE, db.URL, db.SHA, fetch)
    origin = time.perf_counter()
    with db.Store(source) as store:
        if ct.smoke(store) != json.loads((catalog / "machine.json").read_text())["smoke"]:
            raise ValueError("Boundary panel no longer matches the original observations")
        for i, case in enumerate(cases):
            f = journal / f"{i:03}.json.gz"
            if f.exists():
                if not resume:
                    raise FileExistsError(f)
                with gzip.open(f, "rt") as previous:
                    parse(json.load(previous), case)
                continue
            doc = execute(store, case)
            parse(doc, case)
            ct.save_chunk(f, [doc])
            print(
                "completed", i + 1, "of", COUNT, round(time.perf_counter() - origin, 1), flush=True
            )

    def contents():
        for i, case in enumerate(cases):
            with gzip.open(journal / f"{i:03}.json.gz", "rt") as f:
                row = json.load(f)
            parse(row, case)
            yield row

    ct.save_chunk(out / ARCHIVE, contents())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("runs/context"))
    p.add_argument("--catalog", type=Path, default=Path("results/catalog"))
    p.add_argument("--data", type=Path, default=Path("data/retail"))
    p.add_argument("--fetch", action="store_true")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--verify", action="store_true")
    g.add_argument("--resume", action="store_true")
    args = p.parse_args()
    if args.verify:
        print("Verified", sum(1 for _ in stream(args.out, args.catalog)), "crossovers")
    else:
        measure(args.out, args.catalog, args.data, args.resume, args.fetch)


if __name__ == "__main__":
    main()
