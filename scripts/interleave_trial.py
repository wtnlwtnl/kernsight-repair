"""Collect four permutations of the exact same native evaluations around fixed probes."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import random
import time
from pathlib import Path

import physical_trial as source

from kernsight import pilot

SEED = 2750026
PROBE = 250
PERIODS = ("historical", "random", "mixed", "repeat")
FILE = "periods.jsonl.gz"


def identity(physical):
    script = Path(__file__).resolve()
    result = source.sources()
    for p in (script, physical / source.FILE, physical / "machine.json"):
        result[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
    return result


def generator(i, purpose):
    return random.Random(f"{SEED}/{i}/{purpose}")


def layout(i, original, mask):
    n = len(original)
    if (
        n != (13 if mask.bit_count() == 2 else 26)
        or mask.bit_count() not in (1, 2)
        or len(set(original)) != n
        or any(type(t) is not int or not 0 <= t < 200 for t in original)
    ):
        raise ValueError("Incomplete historical short batch")
    tickets = sorted(original) + list(source.HELD)
    arms = tuple(sorted({0, *pilot.subsets(mask)}))
    reference = generator(i, "reference").sample(tickets, n)
    order = list(tickets)
    generator(i, "images").shuffle(order)
    roles = list(PERIODS)
    generator(i, "roles").shuffle(roles)
    return {
        "index": i,
        "original": sorted(original),
        "reference": sorted(reference),
        "images": order,
        "periods": roles,
        "arms": list(arms),
    }


def cohort(physical):
    designs = []
    mixed = 0
    for record in source.stream(physical):
        case = record["case"]
        if case["group"] != "mixed":
            continue
        mixed += 1
        d = record["decision"]
        if not d.get("mask"):
            continue
        token = [b[0] for tag, b in record["log"] if tag == "required"]
        spec = layout(case["index"], token, d["mask"])
        choices = d["reports"]["required"]["choices"]
        if d["mask"] != choices[-1] or not set(choices) <= set(spec["arms"]) - {0}:
            raise ValueError("Historical proposal does not fit the issued action")
        designs.append(
            spec
            | {
                "limits": d["limits"],
                "choices": choices,
                "installed": case["installed"],
                "ops": case["ops"],
            }
        )
    if (
        mixed != 120
        or len(designs) != 65
        or len({d["index"] for d in designs}) != 65
        or sum(len(d["original"]) == 13 for d in designs) != 33
    ):
        raise ValueError("Cohort differs from the 65 frozen proposals")
    generator("global", "cases").shuffle(designs)
    return designs


def tickets(case, name):
    if name not in PERIODS:
        raise ValueError("Unknown period")
    if name == "historical":
        lead = set(case["original"])
    elif name == "random":
        lead = set(case["reference"])
    else:
        lead = set()
    return sorted(case["images"], key=lambda t: t not in lead)


def calls(case):
    arms = case["arms"]
    order = generator(case["index"], "versions")
    priorities = {
        t: order.sample(arms, len(arms)) for t in sorted([*case["images"], *source.rt.EDGES])
    }
    for t in source.rt.EDGES:
        yield "guard", t, priorities[t]
    for name in case["periods"]:
        for i, t in enumerate(tickets(case, name)):
            if i % 8 == 0:
                yield name, PROBE, list(arms)
            yield name, t, priorities[t]


def valid_int(x):
    return type(x) is int and x > 0


def collect(engine, spec):
    start = time.perf_counter_ns()
    calls_done = []
    for role, t, arms in calls(spec):
        a = time.perf_counter_ns()
        b = time.thread_time_ns()
        value = engine.block(spec["ops"], True, t, arms, spec["installed"], role != "guard")
        thread = time.thread_time_ns() - b
        duration = time.perf_counter_ns() - a
        calls_done.append([role, value, a - start, duration, thread])
    return {"case": spec, "calls": calls_done, "duration": time.perf_counter_ns() - start}


def parse(spec, item):
    if spec != item["case"] or not valid_int(item["duration"]):
        raise ValueError("Changed case or elapsed time")
    result = {key: [] for key in PERIODS}
    guards = dict.fromkeys(spec["arms"], True)
    end = 0
    for expected, obs in zip(calls(spec), item["calls"], strict=True):
        name, (ticket, arms, times, delta), when, wall, thread = obs
        timed = name != "guard"
        if (
            expected != (name, ticket, arms)
            or type(when) is not int
            or when < end
            or not valid_int(wall)
            or not valid_int(thread)
            or sum(map(sum, times)) > wall
        ):
            raise ValueError("Unexpected block order, missing binding or invalid clocks")
        end = when + wall
        good, elapsed = {}, {}
        for arm, ns, diff in zip(arms, times, delta, strict=True):
            if (
                len(ns) != 3
                or len(diff) != 3
                or any(type(x) is not int or not 0 <= x <= 255 for x in diff)
                or any(type(x) is not int or (x <= 0 if timed else x != 0) for x in ns)
            ):
                raise ValueError("Malformed kernel result")
            good[arm] = not any(diff)
            elapsed[arm] = tuple(ns)
            if arm == 0 and not good[arm]:
                raise ValueError("Invalid control")
        if timed:
            result[name].append(
                (pilot.Block(ticket, tuple(arms), elapsed, good), when, wall, thread)
            )
        else:
            guards = {a: ok and good[a] for a, ok in guards.items()}
    if end > item["duration"]:
        raise ValueError("Truncated time axis")
    return guards, result


def check(metadata, physical):
    prior = json.loads((physical / "machine.json").read_text())
    if (
        metadata["programs"] != identity(physical)
        or metadata["seed"] != SEED
        or len(metadata["cpus"]) != 1
        or any(prior[k] != metadata[k] for k in prior if k not in ("programs", "cpus", "seed"))
    ):
        raise ValueError("Different versions, runtime, inputs or schedule")


def prepare(base, physical, fetch):
    environment = source.rt.environment(base)
    # Verify the known builds before loading any compiled library.
    previous = json.loads((physical / "machine.json").read_text())
    if any(previous[key] != value for key, value in environment.items()):
        raise ValueError("Rebuild from the historical source and flags first")
    engine = source.rt.Engine(base)
    metadata = {
        **environment,
        "programs": identity(physical),
        "cpus": sorted(os.sched_getaffinity(0)),
        "seed": SEED,
        "pixels_sha": engine.pixel_sha,
        "additional_pixels": source.add_test_set(engine, base, fetch),
        "archive": source.DIGEST,
    }
    check(metadata, physical)
    return engine, metadata


def stream(out, physical):
    check(json.loads((out / "machine.json").read_text()), physical)
    with gzip.open(out / FILE, "rt") as f:
        for spec, line in zip(cohort(physical), f, strict=True):
            row = json.loads(line)
            yield spec, *parse(spec, row)


def measure(out, physical, base, fetch=False, resume=False, test=False):
    engine, metadata = prepare(base, physical, fetch)
    schedule = cohort(physical)
    if test:
        print("Verified sources, build and 500 inputs for", len(schedule), "cases")
        return
    out.mkdir(exist_ok=True, parents=True)
    journal = out / "journal"
    info = out / "machine.json"
    if resume:
        if (
            not journal.is_dir()
            or json.loads(info.read_text()) != metadata
            or (out / FILE).exists()
        ):
            raise ValueError("Cannot resume on this setup")
    else:
        journal.mkdir()
        with info.open("x") as f:
            f.write(json.dumps(metadata, indent=2) + "\n")
    start = time.perf_counter()

    def records():
        for index, spec in enumerate(schedule):
            path = journal / f"{index:03}.json.gz"
            if path.exists():
                with gzip.open(path, "rt") as f:
                    row = json.load(f)
                parse(spec, row)
            else:
                row = collect(engine, spec)
                parse(spec, row)
                source.original.save(path, [row])
            print(index + 1, spec["index"], round(time.perf_counter() - start, 3), flush=True)
            yield row

    source.original.save(out / FILE, records())


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--physical", type=Path, default=Path("results/physical"))
    cli.add_argument("--base", type=Path, default=Path("runs/imaging-env"))
    cli.add_argument("--out", type=Path, default=Path("runs/interleaving"))
    cli.add_argument("--fetch", action="store_true")
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true")
    group.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    measure(args.out, args.physical, args.base, args.fetch, args.resume, args.check)


if __name__ == "__main__":
    main()
