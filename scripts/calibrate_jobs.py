"""Pre-deployment chart calibration, without release labels or induced changes."""

from __future__ import annotations

import argparse
import gzip
import json
import random
import warnings
from itertools import combinations
from pathlib import Path

from replay_functions import load, manifest
from replay_jobs import COUNTS, KEYS, execute, prepare
from threadpoolctl import threadpool_limits

from kernsight.jobs import Observation
from kernsight.monitor import CHANNELS, CHARTS, Stream, calibration

SEED = 912350
LEVELS = (90, 95, 99)
LENGTH = 40


def design():
    rng = random.Random(SEED)
    jobs = [(keys, n) for keys in combinations(KEYS, 3) for n in range(4)]
    rng.shuffle(jobs)
    for i, (names, n) in enumerate(jobs):
        keys = list(names)
        rng.shuffle(keys)
        fast = set(rng.sample(keys, n))
        yield {
            "index": i,
            "keys": keys,
            "versions": ["optimized" if k in fast else "base" for k in keys],
            "counts": [COUNTS[k] for k in keys],
            "seed": rng.getrandbits(52),
        }


def run(spec, functions):
    keys = spec["keys"]
    counts = spec["counts"]
    table = tuple(functions[k][v] for k, v in zip(keys, spec["versions"], strict=True))
    rng = random.Random(spec["seed"])
    trace = []
    for t in range(LENGTH + 3):
        times, _ = execute(table, counts, prepare(keys, rng.getrandbits(60)))
        if t >= 3:
            trace.append(times)
    return {"spec": spec, "trace": trace}


def rebuild(folder):
    streams = []
    with gzip.open(folder / "stable.jsonl.gz", "rt") as data:
        for spec, line in zip(design(), data, strict=True):
            row = json.loads(line)
            if (
                spec != row["spec"]
                or len(row["trace"]) != LENGTH
                or any(
                    len(v) != 3 or any(type(k) is not int or k <= 0 for k in v)
                    for v in row["trace"]
                )
            ):
                raise ValueError("Incomplete or misaligned stable record")
            streams.append(
                Stream.from_records([Observation(v, spec["counts"]) for v in row["trace"]])
            )
    cutoffs = {str(p): calibration(streams, p) for p in LEVELS}
    results = {
        p: {
            g: {key: sum(s.first(g, key, c[g][key]) is not None for s in streams) for key in CHARTS}
            for g in CHANNELS
        }
        for p, c in cutoffs.items()
    }
    return {
        "seed": SEED,
        "episodes": len(streams),
        "length": LENGTH,
        "cutoffs": cutoffs,
        "alarms": results,
        "fixed": {
            g: sum(s.first(g, "contract", 1.0) is not None for s in streams) for g in CHANNELS
        },
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("runs/monitors"))
    p.add_argument("--data", type=Path, default=Path("data/gso"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    path = args.out / "calibration.json"
    if not args.verify:
        args.out.mkdir(exist_ok=True, parents=True)
        if path.exists():
            raise FileExistsError("Use a fresh folder or --verify")
        functions = {
            k: {v: load(args.data, k, v, source) for v in ("base", "optimized")}
            for k, source in manifest().items()
        }
        with (
            warnings.catch_warnings(),
            threadpool_limits(limits=1),
            gzip.open(args.out / "stable.jsonl.gz", "xt") as f,
        ):
            warnings.simplefilter("ignore", FutureWarning)
            for spec in design():
                row = run(spec, functions)
                f.write(json.dumps(row, allow_nan=False) + "\n")
                if (spec["index"] + 1) % 32 == 0:
                    print(spec["index"] + 1, "stable traces", flush=True)
    doc = rebuild(args.out)
    if args.verify:
        if doc != json.loads(path.read_text()):
            raise ValueError("Calibration changed")
    else:
        path.write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n")
    print("Verified", doc["episodes"], "streams")
    print(doc["cutoffs"]["95"], doc["fixed"])


if __name__ == "__main__":
    main()
