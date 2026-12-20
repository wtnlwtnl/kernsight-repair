"""Expensive small transfer study on every item in Chainer's original command."""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import time
from pathlib import Path
from statistics import median

import chainer_runtime as rt
import chainer_study as study
import chainer_trial as ct

SEED = 426604824
CEILING = 3600
REFERENCE = 16
N = 5
PRIMARY = 2
FILE = "launches.jsonl"


def specs():
    used = set()
    for previous, count in ((True, REFERENCE), (False, N)):
        phase = "baseline" if previous else "comparison"
        for i in range(count):
            tag = f"{SEED}/{phase}/{i}"
            seed = random.Random(tag + "/input").getrandbits(32)
            if seed in used:
                raise ValueError("Repeated ticket")
            used.add(seed)
            arms = ["previous"] if previous else list(ct.ARMS)
            random.Random(tag + "/permutation").shuffle(arms)
            for arm in arms:
                yield [phase, i, seed, arm]


def assemble(invoke):
    stopped = set()
    old = []
    pairs = [{} for _ in range(N)]
    censor = []
    reference = None
    for spec in specs():
        which, i, _, a = spec
        if a in stopped:
            continue
        result = invoke(spec)
        if result.get("timeout"):
            if set(result) != {"timeout", "elapsed"} or result["elapsed"] < CEILING * 10**9:
                raise ValueError("Ambiguous censoring")
            stopped.add(a)
            censor.append(spec)
            continue
        valid = ct.validate(result)
        if a in ("previous", 0):
            reference = reference or ct.inventory(result)
            if not valid or ct.inventory(result) != reference:
                raise ValueError("Invalid setup-only control, status or identity")
        if which == "baseline":
            old.append(result)
        else:
            pairs[i][a] = result
    return old, pairs, censor


def inputs(data):
    items = iter(data)

    def get(spec):
        x = next(items, None)
        if x is None or x["spec"] != spec:
            raise ValueError("Launch order changed")
        return x["result"]

    trial = assemble(get)
    if next(items, None) is not None:
        raise ValueError("Unscheduled attempt")
    return trial


def matches(control, result):
    return (
        result["valid"]
        and ct.inventory(result) == ct.inventory(control)
        and result["names"] == control["names"]
    )


def medians(group):
    if not group:
        return {}
    return {
        **{
            k: median(x["ns"][i] for x in group) / 1e9
            for i, k in enumerate(("collect_s", "setup_s", "pytest_s"))
        },
        "sum_s": median(sum(x["ns"][:2]) for x in group) / 1e9,
    }


def contrast(pairs, arm, flags, limits):
    all_values = [d[arm] for d in pairs if arm in d]
    rows = [(d[0], d[arm]) for d in pairs if 0 in d and arm in d and limits]
    observations = []
    ratios = []
    wall = []
    for installed, edit in rows:
        good = matches(installed, edit)
        old, new = (sum(v["ns"][:2]) for v in (installed, edit))
        ratios.append(new / old)
        wall.append(edit["ns"][2] / installed["ns"][2])
        job = 5 * new < 4 * old and new <= sum(limits)
        hits = []
        for j in range(4):
            late = any(j & (1 << i) and edit["ns"][i] > cap for i, cap in enumerate(limits))
            hits.append(bool(good and job and not late))
        observations.append({"valid": good, "hits": hits})
    totals = [sum(r["hits"][j] for r in observations) for j in range(4)]
    valid = sum(r["valid"] for r in observations)
    return {
        "completed": len(all_values),
        "compared": len(rows),
        **medians(all_values),
        "valid": valid,
        "hits": totals,
        "misses": [valid - x for x in totals],
        "guard": flags[arm],
        "median_ratio": median(ratios) if ratios else None,
        "median_wall_ratio": median(wall) if wall else None,
    }


def summarize(records, flags):
    old, pairs, censor = inputs(records)
    limits = (
        [1.5 * median(r["ns"][i] for r in old) for i in range(2)] if len(old) == REFERENCE else []
    )
    comparisons = {study.NAMES[arm]: contrast(pairs, arm, flags, limits) for arm in ct.ARMS}
    picked = comparisons[study.NAMES[PRIMARY]]
    observed = picked["compared"] == N
    return {
        "launches": len(records),
        "censored": censor,
        "seconds": sum(r["result"]["elapsed"] for r in records) / 1e9,
        "peak_kib": max(r["result"].get("peak_kib", 0) for r in records),
        "reference_n": len(old),
        "items": old[0]["n"] if old else None,
        "outcomes": old[0]["steps"] if old else None,
        "reference": medians(old),
        "limits_s": [x / 1e9 for x in limits],
        "primary": study.NAMES[PRIMARY],
        "available": observed,
        "primary_supported": observed and picked["guard"] and picked["hits"][3] == N,
        "comparison": comparisons,
    }


def protocol():
    return {
        "seed": SEED,
        "ceiling": CEILING,
        "part": rt.FULL,
        "sources": {**ct.source(), Path(__file__).name: rt.digest(Path(__file__))},
        "index": rt.it.version(),
    }


def save(path, data):
    path.write_text(json.dumps(data, allow_nan=False, indent=2) + "\n")


def read(out, index):
    machine = json.loads((out / "machine.json").read_text())
    metadata = machine["machine"]
    if (
        machine["plan"] != protocol()
        or len(metadata["affinity"]) != 1
        or metadata["archive"] != rt.SHA256
        or metadata["index"] != rt.it.version()
        or any(ct.source().get(k) != v for k, v in metadata["sources"].items())
    ):
        raise ValueError("Changed environment or program")
    flags, total = study.guards(machine, index)
    rows = [json.loads(line) for line in (out / FILE).read_text().splitlines()]
    return {"stable": total, **summarize(rows, flags)}


def measure(args):
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    log = out / FILE
    dest = out / "machine.json"
    if len(os.sched_getaffinity(0)) != 1:
        raise ValueError("Use a single CPU")
    with rt.unpack(args) as (runner, machine):
        info = {"machine": machine, "plan": protocol()}
        if args.resume:
            if json.loads(dest.read_text()) != info:
                raise ValueError("Resume requires the same sandbox, sources and CPU")
        elif log.exists() or dest.exists():
            raise ValueError("Use --resume or a new directory")
        else:
            save(dest, info)
        rows = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        i = 0
        start = time.perf_counter()
        with log.open("a") as dest_log:

            def execute(spec):
                nonlocal i
                if i < len(rows):
                    if rows[i]["spec"] != spec:
                        raise ValueError("Recorded schedule changed")
                else:
                    before = time.perf_counter_ns()
                    try:
                        result = runner.launch(spec[-1], rt.FULL, spec[2], timeout=CEILING)
                    except subprocess.TimeoutExpired:
                        result = {"timeout": True, "elapsed": time.perf_counter_ns() - before}
                    item = {"spec": spec, "result": result}
                    dest_log.write(json.dumps(item, allow_nan=False) + "\n")
                    dest_log.flush()
                    os.fsync(dest_log.fileno())
                    print(i, spec[0], spec[1], round(time.perf_counter() - start, 2), flush=True)
                    rows.append(item)
                i += 1
                return rows[i - 1]["result"]

            assemble(execute)
        if i != len(rows):
            raise ValueError("Additional measurement")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    rt.cli_options(cli)
    cli.set_defaults(out=Path("runs/full-setup"))
    cli.add_argument("--index", type=Path, default=Path("results/index"))
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        measure(args)
    summary = read(args.out, args.index)
    path = args.out / "study.json"
    if args.verify:
        if summary != json.loads(path.read_text()):
            raise ValueError("Changed full setup results")
    else:
        save(path, summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
