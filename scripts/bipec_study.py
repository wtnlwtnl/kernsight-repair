"""Reconstruct first available upward alarms from every batch result, then act once."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

import alarm_rules as earlier
import bipec_trial as trial

METHODS = ("bipec", "total", "bipec5", "total5")


def first(arr, points):
    starts = dict.fromkeys(METHODS)
    found = {}
    for pos, channel, splits in points:
        before = [0] + splits[:-1]
        after = splits[1:] + [pos + 1]
        for left, at, end in zip(before, splits, after, strict=True):
            if at < 16:
                continue
            previous = float(arr[left:at, channel].mean())
            following = float(arr[at:end, channel].mean())
            for method in METHODS:
                if channel and method.startswith("total"):
                    continue
                if following <= previous * (1.05 if method.endswith("5") else 1):
                    continue
                if method not in found or (pos, channel, at) < tuple(found[method][:3]):
                    starts[method] = pos
                    found[method] = [pos, channel, at, previous, following]
    return starts, found


def evaluate(old, key, arr, spec, st, aux, obs):
    sql = key[0] == "paths"
    if key[1] != old["index"] or spec["change"] != old["switch"]:
        raise ValueError("Wrong assignment or switch")
    if sql:
        _, _, guards, (chart, _, rows, held, _) = aux
        limits = chart.limits
    else:
        _, rows, held = aux
        guards = dict.fromkeys(range(8), True)
        limits = (1.5 * st.expected[0]).tolist()
    starts, explanation = first(arr, obs["points"])
    starts["time"] = st.first("combined", "contract", 1)
    if sql:
        starts["aligned"] = chart.first()
    alg = {}
    cached = {}
    for name, t in starts.items():
        rank = ()
        if t is not None and t >= old["switch"]:
            rank = chart.propose(t, spec["edit"]).orders["plan"][:3] if sql else st.rank(t)
            if rank not in cached:
                cached[rank] = earlier.decision(rows, held, guards, rank, limits, not sql)
        alg[name] = {"at": t, "rank": list(rank), **cached.get(rank, {})}
        if name in ("aligned", "time") and old["algorithms"][name] != alg[name]:
            raise ValueError("Unchanged baseline has a different verdict")
    return {
        "source": key[0],
        "index": key[1],
        "group": old["group"],
        "switch": old["switch"],
        "algorithms": alg,
        "points": explanation,
    }


def study(root, out):
    episodes = []
    cost = {name: Counter() for name in trial.SOURCES}
    with ExitStack() as stack:
        files = {
            s: stack.enter_context(gzip.open(root / "alarm-rules" / (s + ".jsonl.gz"), "rt"))
            for s in trial.SOURCES
        }
        for key, arr, spec, st, aux, r in trial.stream(root, out):
            src = key[0]
            old = json.loads(next(files[src]))
            episodes.append(evaluate(old, key, arr, spec, st, aux, r))
            cost[src].update(
                calls=r["calls"],
                ns=r["ns"],
                any_points=len(r["points"]),
                errors=len(r["errors"]),
                constant=r["constant"],
            )
        if any(next(f, None) is not None for f in files.values()):
            raise ValueError("Mismatched detector opportunities")
    table = {}
    for s in trial.SOURCES:
        subset = [r for r in episodes if r["source"] == s]
        if len(subset) != trial.original.COUNTS[s]:
            raise ValueError("Missing design")
        table[s] = {
            "implementation": dict(cost[s]),
            "groups": {
                g: earlier.compare([r for r in subset if r["group"] == g], "time")
                for g in sorted({r["group"] for r in subset})
            },
        }
    return table, episodes


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/bipec"))
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    table, episodes = study(args.root, args.out)
    path = args.out / "study.json"
    archive = args.out / "decisions.jsonl.gz"
    if args.verify:
        with gzip.open(archive, "rt") as f:
            if table != json.loads(path.read_text()) or episodes != [json.loads(x) for x in f]:
                raise ValueError("Replay disagrees with recorded decisions")
    else:
        raw = "".join(json.dumps(x, allow_nan=False) + "\n" for x in episodes)
        with archive.open("xb") as f:
            f.write(gzip.compress(raw.encode(), mtime=0))
        with path.open("x") as f:
            json.dump(table, f, indent=2, allow_nan=False)
            f.write("\n")
    for name, d in table.items():
        scores = d["groups"]["standard"]
        print(name, d["implementation"], {k: v["boundary"] for k, v in scores.items()})


if __name__ == "__main__":
    main()
