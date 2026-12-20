"""Counterbalance preparation policies on the original, timely fifteen-query releases."""

from __future__ import annotations

import argparse
import contextlib
import gzip
import hashlib
import json
import os
import platform
import random
import time
from pathlib import Path

import engine_runtime as rt
import suite_trial as base

from kernsight import engine_inputs as data
from kernsight import pilot

SEED = 68615977
ORDERS = ("shared", "separate")
COUNT = 39
FILE = "trials.jsonl.gz"


def programs():
    here = Path(__file__)
    return base.programs() | {
        here.name: hashlib.sha256(here.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    }


def cases(suite):
    selected = []
    for s, (chart, *_) in base.stream(suite):
        t = chart.first("combined", "contract", 1)
        if t is not None and t >= s["change"]:
            selected.append((s, t, chart))
    if len(selected) != COUNT or sum(s["sham"] for s, t, c in selected) != 2:
        raise ValueError("Original suite or detection changed")
    random.Random(SEED).shuffle(selected)
    return selected


def periods(s):
    rev = random.Random(f"{SEED}/assignment/{s['index']}").getrandbits(1)
    return list(ORDERS[:: 1 if rev == 0 else -1])


def schedule(s, name):
    start = (SEED << 24) + (s["index"] << 10)
    if name == "check":
        tickets = data.BOUNDARY
    elif name == "held":
        tickets = range(start + 128, start + 192)
    elif name in ORDERS:
        tickets = range(start, start + 19)
    else:
        raise ValueError("Unknown schedule")
    for t in tickets:
        order = list(range(4))
        random.Random(f"{SEED}/order/{s['index']}/{t}").shuffle(order)
        chunks = [order] if name in ("shared", "check") else [[m] for m in order]
        yield t, chunks


def execute(s, engine):
    items = []
    for name in [*periods(s), "held", "check"]:
        log = []
        begin = time.perf_counter_ns()
        for t, chunks in schedule(s, name):
            for ids in chunks:
                pins = [base.BINDING[m] for m in ids]
                log.append(engine.block(data.TASKS, s["size"], t, pins, name != "check"))
        items.append({"name": name, "records": log, "wall": time.perf_counter_ns() - begin})
    return {"spec": s, "periods": items}


def parse(s, doc):
    if doc["spec"] != s or set(doc) != {"spec", "periods"}:
        raise ValueError("Changed deployment")
    invalid = 0
    results = {}
    checks = dict.fromkeys(range(4), True)
    wall = {}
    for name, r in zip([*periods(s), "held", "check"], doc["periods"], strict=True):
        records = iter(r["records"])
        if r["name"] != name or type(r["wall"]) is not int or r["wall"] <= 0:
            raise ValueError("Unexpected period or duration")
        wall[name] = r["wall"]
        rows = []
        measured = 0
        for t, chunks in schedule(s, name):
            elapsed = {}
            valid = {}
            for ids in chunks:
                item = next(records, None)
                if item is None or item[0] != t or item[1] != [base.BINDING[a] for a in ids]:
                    raise ValueError("Wrong input or version order")
                for a, ns, ok in zip(ids, item[2], item[3], strict=True):
                    if (
                        len(ns) != len(data.TASKS)
                        or len(ns) != len(ok)
                        or any(type(v) is not bool for v in ok)
                        or any(
                            type(x) is not int or not (x == 0 if name == "check" else x > 0)
                            for x in ns
                        )
                    ):
                        raise ValueError("Missing verdict or invalid timing")
                    invalid += len(ok) - sum(ok)
                    measured += sum(ns)
                    elapsed[a] = tuple(ns)
                    valid[a] = all(ok)
            if not valid[0]:
                raise ValueError("Failed control")
            if name == "check":
                checks = {m: checks[m] and valid[m] for m in checks}
            else:
                rows.append(pilot.Block(t, tuple(elapsed), elapsed, valid))
        if list(records) or measured > wall[name]:
            raise ValueError("Extra records or inconsistent period cost")
        if rows:
            results[name] = rows
    if [(r.token, r.order) for r in results["shared"]] != [
        (r.token, r.order) for r in results["separate"]
    ] or len({r.token for mode in ("shared", "held") for r in results[mode]}) != 83:
        raise ValueError("Unmatched requests or assessment overlap")
    return results, checks, invalid, wall


def stream(out, suite):
    info = json.loads((out / "machine.json").read_text())
    old = json.loads((suite / "machine.json").read_text())
    if (
        info["programs"] != programs()
        or info["seed"] != SEED
        or len(info["cpus"]) != 1
        or info["workers"] != old["workers"]
    ):
        raise ValueError("Changed study or worker environment")
    with gzip.open(out / FILE, "rt") as f:
        for (s, t, chart), line in zip(cases(suite), f, strict=True):
            yield s, t, chart, parse(s, json.loads(line))


def measure(out, suite, envs, resume):
    journal = out / "journal"
    meta = out / "machine.json"
    if (out / FILE).exists() or (journal.exists() and not resume):
        raise FileExistsError("Specify a fresh output or resume the same incomplete run")
    journal.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    cpus = sorted(os.sched_getaffinity(0))
    ready = rt.preflight(envs)
    if len(cpus) != 1 or ready != json.loads((suite / "machine.json").read_text())["workers"]:
        raise ValueError("Use one CPU and original worker builds")
    info = {
        "programs": programs(),
        "seed": SEED,
        "cpus": cpus,
        "workers": ready,
        "arch": platform.machine(),
    }
    if meta.exists():
        if not resume or json.loads(meta.read_text()) != info:
            raise ValueError("Changed measurement code or environment")
    else:
        with meta.open("x") as f:
            json.dump(info, f, indent=2)
            f.write("\n")
    selected = cases(suite)
    with contextlib.ExitStack() as stack:
        workers = {v: stack.enter_context(rt.engine(envs, v)) for v in rt.VERSIONS[1:]}
        if any(ready[v] != w.env for v, w in workers.items()):
            raise ValueError("Different worker")
        for i, (s, _, _) in enumerate(selected):
            file = journal / f"{i:02}.json.gz"
            if file.exists():
                with gzip.open(file, "rt") as f:
                    parse(s, json.load(f))
            else:
                doc = execute(s, workers[s["release"]])
                parse(s, doc)
                base.individual.save(file, [doc])
            print(i + 1, "of", COUNT, round(time.perf_counter() - start, 1), flush=True)

    def ordered():
        for i, (s, _, _) in enumerate(selected):
            with gzip.open(journal / f"{i:02}.json.gz", "rt") as f:
                doc = json.load(f)
            parse(s, doc)
            yield doc

    base.individual.save(out / FILE, ordered())


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--suite", type=Path, default=Path("results/suite"))
    cli.add_argument("--envs", type=Path, default=Path("runs/polars-env"))
    cli.add_argument("--out", type=Path, default=Path("runs/suite-order"))
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--verify", action="store_true")
    group.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        measure(args.out, args.suite, args.envs, args.resume)
    print("Verified", sum(1 for _ in stream(args.out, args.suite)), "paired trials")


if __name__ == "__main__":
    main()
