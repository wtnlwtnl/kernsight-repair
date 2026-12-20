"""Balanced first-alarm comparison on separate in-memory SQLite snapshots."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import platform
import random
import sqlite3
import time
from itertools import combinations, permutations
from pathlib import Path
from statistics import median

from kernsight import experiment, index_demo

METHODS = ("two", "three", "rank")
SEED = 716921
GOAL = ("returns",)


def schedule():
    groups = list(permutations(METHODS)) * 20
    random.Random(SEED).shuffle(groups)
    return list(enumerate(groups, start=864001))


def launch(out):
    out.mkdir(parents=True, exist_ok=False)
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) != 1:
        raise ValueError("Pin the live comparison to one CPU")
    with (out / "machine.json").open("x") as f:
        json.dump(
            {
                "seed": SEED,
                "python": platform.python_version(),
                "sqlite": sqlite3.sqlite_version,
                "system": platform.system(),
                "arch": platform.machine(),
                "affinity": cpus,
                "nice": os.nice(0),
            },
            f,
            indent=2,
        )
        f.write("\n")
    start = time.perf_counter()
    with gzip.open(out / "blocks.jsonl.gz", "xt") as f:
        for seed, group in schedule():
            for name in group:
                record, summary = index_demo.demo(
                    seed=seed,
                    goals=GOAL,
                    prune=True,
                    detector=name,
                )
                json.dump([name, record, summary], f, separators=(",", ":"), allow_nan=False)
                f.write("\n")
            if seed % 10 == 0:
                print(seed, round(time.perf_counter() - start, 2), flush=True)


def classify(seed, detector, record, summary):
    trace = experiment.replay(record)
    if (
        trace["seed"] != seed
        or trace["prune"] is not True
        or trace.get("detector", "two") != detector
        or trace["schema"] != experiment.VERSION
        or trace["stages"] != list(index_demo.LAYOUT.stages)
        or trace["sites"] != [[s, list(st)] for s, st in index_demo.LAYOUT.sites]
        or trace["observed"] > 80
    ):
        raise ValueError("Unexpected seed, layout, rule or cost")
    request = (trace["alarm"] or {}).get("position")
    n = len(trace["history_ns"])
    early = request is not None and request <= 24
    if (
        n != (36 if request is None else request)
        or n > 36
        or early != (trace["status"] == "no_editable_snapshot")
    ):
        raise ValueError("Unexplained monitoring stop")
    edits = list(experiment.recommend(trace, GOAL) or ())
    outcome = summary["disposable_check"]
    allowed = (
        ["interrupted_before_change"]
        if early
        else (["validated", "reverted"] if edits else ["no_recommendation"])
    )
    expected = {
        "status": trace["status"],
        "request": request,
        "ranked": (trace["alarm"] or {}).get("ranked", []),
        "decision_executions": trace["observed"],
        "scope": trace["scope"],
        "protected": list(GOAL),
        "radius_bp": 0,
        "suggested_edits": edits,
        "disposable_check": outcome,
        "binding_restored": True,
    }
    if outcome not in allowed or expected != summary:
        raise ValueError("Unreconciled intervention check")
    return {
        "early": early,
        "silent": request is None,
        "lag": request - 24 if request and request > 24 else None,
        "complete": trace["status"] == "complete",
        "success": trace["status"] == "complete" and outcome == "validated",
        "reverted": outcome == "reverted",
        "cost": trace["observed"],
    }


def count(values):
    times = [r["lag"] for r in values if r["lag"] is not None]
    totals = {
        k: sum(r[k] for r in values)
        for k in (
            "early",
            "silent",
            "complete",
            "success",
            "reverted",
            "cost",
        )
    }
    if len(values) != totals["early"] + totals["silent"] + len(times):
        raise ValueError("Missing alarms")
    return {
        "n": len(values),
        **totals,
        "timely": len(times),
        "median_changed_requests": median(times) if times else None,
    }


def study(out):
    machine = json.loads((out / "machine.json").read_text())
    if machine["seed"] != SEED or len(machine["affinity"]) != 1:
        raise ValueError("Unexpected assignment or CPU set")
    answers = {m: [] for m in METHODS}
    by_position = {m: [[], [], []] for m in METHODS}
    with gzip.open(out / "blocks.jsonl.gz", "rt") as f:
        for seed, order in schedule():
            for slot, m in enumerate(order):
                saved, receipt, summary = json.loads(next(f))
                if saved != m:
                    raise ValueError("Unexpected method order")
                run = classify(seed, m, receipt, summary)
                answers[m].append(run)
                by_position[m][slot].append(run)
        if f.read():
            raise ValueError("Extra seeds after 120 blocks")
    contrasts = {}
    for a, b in combinations(METHODS, 2):
        pairs = list(zip(answers[a], answers[b], strict=True))
        contrasts[f"{a}_vs_{b}"] = {
            "first_only": sum(x["success"] and not y["success"] for x, y in pairs),
            "second_only": sum(y["success"] and not x["success"] for x, y in pairs),
            "both": sum(x["success"] and y["success"] for x, y in pairs),
            "neither": sum(not x["success"] and not y["success"] for x, y in pairs),
        }
    return {
        "totals": {k: count(v) for k, v in answers.items()},
        "slots": {k: [count(w) for w in v] for k, v in by_position.items()},
        "paired": contrasts,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("runs/rank-live"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not args.verify:
        launch(args.out)
    results = study(args.out)
    target = args.out / "study.json"
    if args.verify:
        if results != json.loads(target.read_text()):
            raise ValueError("Summary changed")
    else:
        with target.open("x") as f:
            json.dump(results, f, indent=2, allow_nan=False)
            f.write("\n")
    print(results["totals"], flush=True)
