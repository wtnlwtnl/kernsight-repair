"""Paired effects of grid and penalty on jobs and MongoDB triage."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import bipec_grid_trial as trial
import bipec_study as jobs
import mongo_study as triage

METHODS = ("published", "dense", "lower")
TREATMENTS = dict(zip(trial.TAGS, METHODS[1:], strict=True))


def job(root, records, read):
    episodes = []
    for (key, arr, spec, st, aux), default in zip(trial.bi.questions(root), records, strict=True):
        if key[0] != default["source"] or key[1] != default["index"]:
            raise ValueError("Different job")
        raw = read(["job", key], arr, list(range(16, len(arr))))
        entry = {k: default[k] for k in ("source", "index", "switch", "group")}
        actions = {METHODS[0]: default["algorithms"]["bipec"]}
        for pen, method in TREATMENTS.items():
            replay = jobs.evaluate(default, key, arr, spec, st, aux, raw[pen])
            actions[method] = replay["algorithms"]["bipec"]
        entry["algorithms"] = actions
        episodes.append(entry)
    return episodes


def contrasts(episodes):
    rows = jobs.earlier.compare(episodes, METHODS[0])
    for i, k in enumerate(METHODS):
        paired = jobs.earlier.compare(episodes, METHODS[max(0, i - 1)])[k]
        rows[k]["previous"] = METHODS[max(0, i - 1)]
        rows[k]["gained_previous"] = paired["gain"]
        rows[k]["lost_previous"] = paired["loss"]
    return rows


def summarize_jobs(root, episodes):
    default = json.loads((root / "bipec" / "study.json").read_text())
    grouped = defaultdict(lambda: defaultdict(list))
    for row in episodes:
        grouped[row["source"]][row["group"]].append(row)
    if sorted(grouped) != sorted(default):
        raise ValueError("Changed sources")
    out = {}
    for src, by_group in grouped.items():
        if sorted(by_group) != sorted(default[src]["groups"]):
            raise ValueError("Missing study group")
        out[src] = {}
        for name, rows in by_group.items():
            counts = contrasts(rows)
            old = default[src]["groups"][name]["bipec"]
            if any(
                counts["published"][k] != v
                for k, v in old.items()
                if k not in ("gain", "loss", "both", "neither")
            ):
                raise ValueError("Different support from the original replay")
            out[src][name] = counts
    return out


def nearest(raw):
    return min((abs(i - 24) for _, _, splits in raw["points"] for i in splits), default=None)


def mongo(root, records, read):
    episodes = []
    for window, old in zip(triage.cohort.load(root / "mongo"), records, strict=True):
        if (
            window["id"] != old["id"]
            or (window["label"] == "true_positive") != old["positive"]
            or window["commit"] != old["commit"]
        ):
            raise ValueError("Different MongoDB alert or triage")
        entry = {k: old[k] for k in ("id", "positive", "commit")}
        distance = {"published": old["distance"]["short_bipec"]}
        first = {}
        for tag, x, positions in trial.mongo.windows(window):
            if tag == "long":
                continue
            arr = trial.mongo.normalize(x)
            raw = read([tag, old["id"]], arr, positions)
            if tag == "short":
                for pen, method in TREATMENTS.items():
                    distance[method] = nearest(raw[pen])
            elif tag == "first":
                first["published"] = old["first"]["bipec"]
                for pen, method in TREATMENTS.items():
                    first[method] = triage.first_up(arr[:, 0], "bipec", raw[pen])
            else:
                raise ValueError("No other strata")
        if bool(first) != bool(old["first"]):
            raise ValueError("Different signs")
        episodes.append({**entry, "distance": distance, "arrival": first})
    return episodes


def agreement(rows, key):
    times = [r["arrival"][key] for r in rows]
    names = ["silent" if x is None else ("early" if x < 24 else "timely") for x in times]
    delays = [x - 24 for x in times if x is not None and x >= 24]
    return {
        "all": {
            "early": names.count("early"),
            "timely": len(delays),
            "silent": names.count("silent"),
            "total": len(rows),
            "median": triage.median(delays) if delays else None,
        },
        "agreement": triage.measure(rows, [n == "timely" for n in names]),
    }


def summarize_mongo(root, rows):
    default = json.loads((root / "mongo" / "study.json").read_text())
    subset = [r for r in rows if r["arrival"]]
    if (len(rows), len(subset)) != (8079, 3977):
        raise ValueError("Missing MongoDB windows")
    out = {}
    for key in METHODS:
        d = [r["distance"][key] for r in rows]
        out[key] = {
            "within_two": triage.measure(rows, [x is not None and x <= 2 for x in d]),
            "exact": triage.measure(rows, [x == 0 for x in d]),
            "first": agreement(subset, key),
        }
    base = out["published"]
    if (
        base["within_two"] != default["all"]["all"]["short_bipec"]
        or base["exact"] != default["all"]["all"]["short_bipec_exact"]
        or any(v != default["deployment"]["bipec"][k] for k, v in base["first"].items())
    ):
        raise ValueError("Different default-method answers")
    return out


def study(root, out):
    trial.check(root, json.loads((out / "machine.json").read_text()))
    execution = defaultdict(Counter)
    with gzip.open(out / trial.RAW, "rt") as src:
        scans = map(json.loads, src)

        def read(key, arr, pos):
            row = next(scans)
            trial.validate(key, arr, pos, row)
            for p, r in row["response"].items():
                execution[key[0] + "_" + TREATMENTS[p]].update(
                    calls=r["calls"], ns=r["ns"], errors=len(r["errors"]), constant=r["constant"]
                )
            return row["response"]

        with gzip.open(root / "bipec" / "decisions.jsonl.gz", "rt") as src_jobs:
            j = job(root, map(json.loads, src_jobs), read)
        with gzip.open(root / "mongo" / "decisions.jsonl.gz", "rt") as src_mongo:
            m = mongo(root, map(json.loads, src_mongo), read)
        if next(scans, None) is not None:
            raise ValueError("Extra calls")
    return {
        "execution": dict(execution),
        "jobs": summarize_jobs(root, j),
        "mongo": summarize_mongo(root, m),
    }, j + m


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/bipec-grid"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    data, rows = study(args.root, args.out)
    dest = args.out / "study.json"
    archive = args.out / "decisions.jsonl.gz"
    if args.verify:
        with gzip.open(archive, "rt") as f:
            if data != json.loads(dest.read_text()) or rows != list(map(json.loads, f)):
                raise ValueError("Archived grid sensitivity disagrees")
    else:
        raw = "".join(json.dumps(x, allow_nan=False) + "\n" for x in rows).encode()
        with archive.open("xb") as f:
            f.write(gzip.compress(raw, mtime=0))
        with dest.open("x") as f:
            json.dump(data, f, indent=2, allow_nan=False)
            f.write("\n")
    for src, items in data["jobs"].items():
        print(src, [v["boundary"] for v in items["standard"].values()])
    print("mongo", [v["within_two"]["balanced"] for v in data["mongo"].values()])


if __name__ == "__main__":
    main()
