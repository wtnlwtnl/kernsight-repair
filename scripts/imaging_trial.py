"""All six late Pillow-SIMD changes, evaluated on fixed disjoint BSDS300 partitions."""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
import os
import random
import time
from pathlib import Path

import imaging_runtime as rt

from kernsight import deadlines, jobs, monitor, pilot

SEED = 19346217
MODES = ("linked", "separate")
GROUPS = ("mixed", "forward", "reversed", "sham")
FILE = "kernels.jsonl.gz"


def sources():
    return {
        p.name: rt.sha(p.read_bytes().replace(b"\r\n", b"\n"))
        for p in (
            Path(__file__),
            Path(rt.__file__),
            rt.MANIFEST,
            rt.SOURCE,
            *(Path(x.__file__) for x in (deadlines, jobs, monitor, pilot)),
        )
    }


def deployments():
    rng = random.Random(SEED)
    series = []
    for ops in itertools.combinations(range(len(rt.TARGETS)), 3):
        for index in range(9):
            installed = min(index, 7)
            prior = installed if index == 8 else 7 - installed
            group = {0: "reversed", 7: "forward", 8: "sham"}.get(index, "mixed")
            series.append(
                {
                    "ops": list(ops),
                    "installed": installed,
                    "previous": prior,
                    "group": group,
                    "change": rng.randint(20, 28),
                    "first": rng.choice(MODES),
                }
            )
    rng.shuffle(series)
    return [dict(x, index=i) for i, x in enumerate(series)]


def modes(s):
    return MODES if s["first"] == MODES[0] else MODES[::-1]


def cases():
    for s in deployments():
        for mode in modes(s):
            yield dict(s, mode=mode)


def schedule(s):
    rng = random.Random(f"{SEED}/{s['index']}")
    learn = rng.sample(range(200), 200)
    test = rng.sample(range(200, 300), 100)
    for t in learn[:3]:
        yield "warm", t, [0], s["previous"]
    for j, t in enumerate(learn[3 : s["change"] + 15]):
        yield "monitor", t, [0], s["previous"] if j < s["change"] else s["installed"]
    for phase, tokens in (("decision", learn[60:89]), ("check", rt.EDGES), ("held", test)):
        for t in tokens:
            yield phase, t, rng.sample(range(8), 8), s["installed"]


def measure_case(engine, s):
    return {
        "case": s,
        "log": [
            [
                phase,
                spec,
                engine.block(
                    s["ops"], s["mode"] == "linked", t, order, spec, phase not in ("warm", "check")
                ),
            ]
            for phase, t, order, spec in schedule(s)
        ],
    }


def parse(s, doc, tolerance=0):
    if (
        set(doc) != {"case", "log"}
        or doc["case"] != s
        or type(tolerance) is not int
        or tolerance not in (0, 1)
    ):
        raise ValueError("Different case or output requirement")
    history, decision, held = [], [], []
    guard = dict.fromkeys(range(8), True)
    invalid = dict.fromkeys(("decision", "held", "check"), 0)
    maximum = [0] * 3
    seen = set()
    for (phase, t, order, v), item in zip(schedule(s), doc["log"], strict=True):
        kind, revision, (ticket, ran, times, changes) = item
        if (
            (kind, ticket, ran, revision) != (phase, t, order, v)
            or t in seen
            or (phase == "held") != (200 <= t < 300)
            or (phase == "check") != (t in rt.EDGES)
        ):
            raise ValueError("Changed phase, input, binding order or split")
        seen.add(t)
        data, valid = {}, {}
        timed = phase not in ("check", "warm")
        for a, elapsed, errors in zip(order, times, changes, strict=True):
            if (
                len(elapsed) != 3
                or len(errors) != 3
                or any(type(x) is not int or (x <= 0 if timed else x != 0) for x in elapsed)
                or any(type(x) is not int or not 0 <= x <= 255 for x in errors)
                or (not a and any(errors))
            ):
                raise ValueError("Invalid time or pixel difference")
            data[a] = tuple(elapsed)
            valid[a] = max(errors) <= tolerance
            if phase in invalid:
                invalid[phase] += int(not valid[a])
                maximum = [max(x, y) for x, y in zip(maximum, errors, strict=True)]
        if phase == "monitor":
            history.append(jobs.Observation(data[0], (1, 1, 1)))
        elif phase == "check":
            guard = {a: guard[a] and valid[a] for a in guard}
        elif phase in ("decision", "held"):
            row = pilot.Block(ticket, tuple(order), data, valid)
            (decision if phase == "decision" else held).append(row)
    chart = monitor.Stream.from_records(history)
    return chart, decision, held, guard, invalid, maximum


def stream(out, tolerance=0):
    env = json.loads((out / "machine.json").read_text())
    if (
        env["programs"] != sources()
        or len(env["cpus"]) != 1
        or env["seed"] != SEED
        or set(env["libraries"]) != set(rt.VERSIONS)
        or env["flags"] != list(rt.FLAGS)
        or len(env["pixels_sha"]) != 64
    ):
        raise ValueError("Measurement environment or source changed")
    with gzip.open(out / FILE, "rt") as f:
        for s, line in zip(cases(), f, strict=True):
            yield s, parse(s, json.loads(line), tolerance)


def save(path, data):
    temp = path.with_suffix(".part")
    if path.exists():
        raise FileExistsError(path)
    with (
        temp.open("wb") as raw,
        gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as compressed,
    ):
        for row in data:
            compressed.write(
                (json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n").encode()
            )
    temp.replace(path)


def measure(out, base, resume):
    start = time.perf_counter()
    journal = out / "journal"
    if (out / FILE).exists() or (journal.exists() and not resume):
        raise FileExistsError("Choose an empty study or resume a matching incomplete one")
    journal.mkdir(exist_ok=True, parents=True)
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) != 1:
        raise ValueError("Time on a single CPU")
    engine = rt.Engine(base)
    env = {
        **rt.environment(base),
        "programs": sources(),
        "cpus": cpus,
        "seed": SEED,
        "pixels_sha": engine.pixel_sha,
    }
    meta = out / "machine.json"
    if meta.exists():
        if not resume or json.loads(meta.read_text()) != env:
            raise ValueError("Changes to engine or decoded pixels")
    else:
        with meta.open("x") as f:
            json.dump(env, f, indent=2)
            f.write("\n")

    def cases_in_order():
        for i, s in enumerate(cases()):
            path = journal / f"{i:03}.json.gz"
            if path.exists():
                with gzip.open(path, "rt") as f:
                    doc = json.load(f)
                parse(s, doc)
            else:
                doc = measure_case(engine, s)
                parse(s, doc)
                save(path, [doc])
            if i % 4 == 3 or i == 0:
                print(i + 1, "of", 360, round(time.perf_counter() - start, 2), flush=True)
            yield doc

    save(out / FILE, cases_in_order())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--base", type=Path, default=Path("runs/imaging-env"))
    cli.add_argument("--out", type=Path, default=Path("runs/imaging"))
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--verify", action="store_true")
    group.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        measure(args.out, args.base, args.resume)
    print("Verified", sum(1 for _ in stream(args.out)), "jobs")
