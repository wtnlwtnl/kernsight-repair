"""Test the domain of a frozen SQLite outer-join guard after observing the upstream repair."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import random
import shutil
import tempfile
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path
from statistics import median

import dbregress_data as data
import dbregress_trial as prior
import guarded_build as build
import guarded_trial as trial

from kernsight import retention as rules
from kernsight.sql_guards import LEFT

N = 20
SEED = 8052431
VERSIONS = ("base", "candidate", "guard", "fixed")
LAYOUTS = {
    "alias": "CREATE TABLE t(a INTEGER PRIMARY KEY);",
    "index": "CREATE TABLE t(a INT PRIMARY KEY);",
    "without": "CREATE TABLE t(a INTEGER PRIMARY KEY) WITHOUT ROWID;",
}


def tasks():
    used = set()
    old = {q.setup for case, _, _, _, ops in rules.requests() if case == LEFT for q in ops}
    for i in range(N):
        key = f"{SEED}/{i}"
        ops = list(rules.rowids(random.Random(key + "/keys")))
        if ops[0].setup in old | used or len({t.setup for t in ops}) != 1:
            raise ValueError("Unexpected repeat of inputs")
        used.add(ops[0].setup)
        random.Random(key + "/operations").shuffle(ops)
        layouts = list(LAYOUTS)
        random.Random(key + "/layout").shuffle(layouts)
        for code in layouts:
            arms = list(VERSIONS)
            random.Random(key + "/binding/" + code).shuffle(arms)
            for arm in arms:
                for o in ops:
                    if o.setup.count(LAYOUTS["alias"]) != 1:
                        raise ValueError("Changed table definition")
                    t = replace(o, setup=o.setup.replace(LAYOUTS["alias"], LAYOUTS[code]))
                    yield [i, code, arm, t.label, data.signature(asdict(t))], t


def binaries(args, check):
    builds = build.check(args.root, args.out)
    roster = trial.controls(args, builds, check)
    _, log = build.roster(args.root)[LEFT]
    fixed = next(r for r in log["builds"] if r["key"] == "fixed")
    return roster[LEFT][1] | {
        "fixed": (args.original / LEFT / "fixed", fixed["artifacts"]["runner"])
    }


def signature(args, bins):
    return {
        "hashes": {
            p.name: data.digest(p.read_bytes())
            for p in (
                Path(__file__),
                Path(rules.__file__),
                Path(trial.__file__),
                Path(prior.__file__),
                args.out / "build.json",
                args.out / "study.json",
            )
        },
        "seed": SEED,
        "n": N,
        "binaries": {k: v[1] for k, v in bins.items()},
    }


def run(args):
    bins = binaries(args, True)
    host = trial.machine()
    if len(host["affinity"]) != 1:
        raise ValueError("Use a single logical CPU")
    output = args.out / "layout.jsonl.gz"
    journal = args.out / "layout.jsonl"
    meta = args.out / "layout-input.json"
    if output.exists() or (not args.resume and (journal.exists() or meta.exists())):
        raise FileExistsError("Use a new run or verify archived measurements")
    if args.resume and not (meta.exists() and journal.exists()):
        raise ValueError("No matching journal")
    data.save(meta, {"machine": host, "inputs": signature(args, bins)})
    done = journal.read_text().splitlines() if journal.exists() else []
    if done and not journal.read_bytes().endswith(b"\n"):
        raise ValueError("Inspect interrupted record before proceeding")
    spec = build.roster(args.root)[LEFT][0]
    with tempfile.TemporaryDirectory(dir=args.cache) as tmp, journal.open("a") as stream:
        directory = Path(tmp).resolve()
        for arm, (path, sha) in bins.items():
            dest = directory / arm
            shutil.copy2(path, dest)
            if data.digest(dest.read_bytes()) != sha:
                raise ValueError("Changed driver")
        for n, (key, op) in enumerate(tasks(), 1):
            if n <= len(done):
                if json.loads(done[n - 1])[0] != key:
                    raise ValueError("Changed schedule")
                continue
            i, layout, arm, stage, _ = key
            (directory / "setup").write_text(op.setup)
            (directory / stage).write_text(op.query)
            record = prior.launch(directory, {**spec, "repeats": op.repeats}, arm, stage)
            stream.write(json.dumps([key, record], allow_nan=False, separators=(",", ":")) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            if n % 24 == 0:
                print(i, layout, n, flush=True)
        if n != N * 24 or len(done) > n:
            raise ValueError("Invalid trial length")
    with output.open("xb") as f:
        f.write(gzip.compress(journal.read_bytes(), mtime=0))


def summarize(pairs, metric):
    counts = Counter()
    stats = {}
    for arm in ("guard", "fixed"):
        compared = []
        for i, row in pairs.items():
            valid = all(
                ops.get(stage) is not None and ops[stage].get(metric) is not None
                for ops in row.values()
                for stage in rules.STAGES
            )
            if not valid:
                continue
            records = {a: rules.Cost(*(b[t][metric] for t in rules.STAGES)) for a, b in row.items()}
            incumbent = records["candidate"]
            c = records[arm]
            ok = rules.meets(records["base"], incumbent, c)
            compared.append(
                {
                    "token": i,
                    "saved": 5 * c.q < 4 * incumbent.q,
                    "equal": c.q == incumbent.q,
                    "ratio": incumbent.q / c.q,
                    "control_ratio": incumbent.p / c.p,
                    "total_ratio": incumbent.total / c.total,
                    "recovery": ok.recovery,
                    "retained": ok.retention,
                    "cost": c.components(),
                }
            )
        stats[arm] = {
            "valid": len(compared),
            **{k: sum(t[k] for t in compared) for k in ("saved", "equal", "recovery", "retained")},
            **{
                k: median(t[k] for t in compared) if compared else None
                for k in ("ratio", "control_ratio", "total_ratio")
            },
            "ledger": compared,
        }
    for g, f in zip(*(v["ledger"] for v in stats.values()), strict=True):
        if g["token"] != f["token"]:
            raise ValueError("Unpaired records")
        counts[
            ("both" if f["retained"] else "guard")
            if g["retained"]
            else ("fixed" if f["retained"] else "neither")
        ] += 1
    return stats | {"retained": dict(counts)}


def inspect(args):
    observed = json.loads((args.out / "layout-input.json").read_text())
    if (
        observed["inputs"] != signature(args, binaries(args, False))
        or len(observed["machine"]["affinity"]) != 1
    ):
        raise ValueError("Changed schedule, inputs or tools")
    spec = build.roster(args.root)[LEFT][0]
    rows = {k: {} for k in LAYOUTS}
    status = Counter()
    with gzip.open(args.out / "layout.jsonl.gz", "rt") as stream:
        for (key, t), (record, r) in zip(tasks(), map(json.loads, stream), strict=True):
            if key != record:
                raise ValueError("Incorrect order")
            i, layout, arm, stage, _ = key
            expected = {"rows": t.count, "digest": t.digest}
            valid = prior.valid({**spec, "expected": expected}, stage, r)
            status["valid" if valid else ("different" if r["status"] == "ok" else r["status"])] += 1
            row = rows[layout].setdefault(i, {}).setdefault(arm, {})
            if stage in row:
                raise ValueError("Duplicate query")
            row[stage] = r if valid else None
    analysis = {}
    for layout, d in rows.items():
        if len(d) != N or any(set(r) != set(VERSIONS) for r in d.values()):
            raise ValueError("Incomplete panel")
        result = {k: summarize(d, k) for k in ("time", "vm_steps")}
        step = result["vm_steps"]
        expected = "saved" if layout == "alias" else "equal"
        result["as_predicted"] = step["guard"][expected] == step["fixed"]["saved"] == N
        analysis[layout] = result
    return {"status": dict(status), "layouts": analysis}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    build.options(cli)
    opt = cli.add_mutually_exclusive_group()
    opt.add_argument("--resume", action="store_true")
    opt.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        run(args)
    record = inspect(args)
    path = args.out / "layout.json"
    if args.verify:
        if json.loads(path.read_text()) != json.loads(json.dumps(record)):
            raise ValueError("Different key-layout outcomes")
    else:
        data.save(path, record)
    print(record["status"])
    for k, v in record["layouts"].items():
        print(k, v["as_predicted"], v["time"]["retained"], v["vm_steps"]["retained"])
