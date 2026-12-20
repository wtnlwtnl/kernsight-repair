"""Compile and fingerprint the two hand-written SQLite alternatives and controls."""

from __future__ import annotations

import argparse
import fnmatch
import gzip
import json
import shutil
import time
from pathlib import Path

import dbregress_build as build
import dbregress_data as data
import dbregress_trial as trial

from kernsight import sql_guards as source

ARMS = ("candidate", "guard")


def options(cli):
    cli.add_argument("--data", type=Path, default=Path("data/dbregress"))
    cli.add_argument("--root", type=Path, default=Path("results/dbregress"))
    cli.add_argument("--original", type=Path, default=Path("runs/dbregress-bin"))
    cli.add_argument("--cache", type=Path, default=Path("runs/guarded-bin"))
    cli.add_argument("--out", type=Path, default=Path("runs/guarded"))


def roster(root):
    cases = {s["name"]: (s, log) for s, log in trial.roster(root) if s["name"] in source.GUARDS}
    if cases.keys() != source.GUARDS.keys():
        raise ValueError("Both vetoed cases required")
    return cases


def signature(root):
    return {
        p.name: data.digest(p.read_bytes())
        for p in (
            Path(__file__),
            Path(source.__file__),
            Path(build.__file__),
            Path(data.__file__),
            root / "sources.json",
            root / "build.json",
        )
    }


def tests(tree, guard):
    selected = sorted(
        p
        for p in (tree / "test").glob("*.test")
        if any(fnmatch.fnmatchcase(p.name, pattern) for pattern in guard.tests)
    )
    if not selected or any(not p.is_file() or p.is_symlink() for p in selected):
        raise ValueError("No usable test inventory")
    return {f"test/{p.name}": data.digest(p.read_bytes()) for p in selected}


def baseline(log):
    return next(e["artifacts"] for e in log["builds"] if e["key"] == "candidate")


def compile_one(args, arm, spec, log, inputs, sdk):
    name = spec["name"]
    guard = source.GUARDS[name]
    cache = args.cache / name
    cache.mkdir(parents=True, exist_ok=True)
    record = cache / f"{arm}.json"
    tree = (cache / arm).resolve()
    if record.exists():
        result = json.loads(record.read_text())
        validate_entry(tree, result, guard)
        return result
    tree.mkdir(exist_ok=False)
    # Restore only the introducing revision. Neither this loop nor the
    # intervention function receives source text of the later repair.
    build.restore(args.data, spec, "candidate", tree)
    original = (tree / guard.file).read_bytes()
    patch = guard.patch(original)
    if arm == "guard":
        with (cache / "change.diff").open("x") as handle:
            handle.write(patch)
        (tree / guard.file).write_bytes(guard.apply(original))
    changed = data.digest((tree / guard.file).read_bytes())
    inventory = tests(tree, guard)
    t0 = time.monotonic()
    r = build.make(tree, sdk, spec, inputs["driver.c"])
    if not r["ok"]:
        raise ValueError(r)
    artifacts = r["artifacts"]
    if arm == "candidate" and artifacts != baseline(log):
        raise ValueError("Original amalgamation or runner was not reproduced")
    shutil.copy2(tree / "runner", cache / (arm + ".bin"))
    proc = build.build_cmd(tree, sdk, "make", "-j1", "testfixture", timeout=600)
    if proc.returncode:
        raise ValueError(proc.stderr[-3000:])
    row = {
        "name": name,
        "arm": arm,
        "source": signature(args.root),
        "seconds": time.monotonic() - t0,
        "inventory": inventory,
        "artifacts": artifacts | {"testfixture": data.digest((tree / "testfixture").read_bytes())},
        "before": data.digest(original),
        "after": changed,
        "patch": data.digest(patch.encode()),
    }
    validate_entry(tree, row, guard)
    data.save(record, row)
    print(name, arm, len(inventory), round(row["seconds"], 1), flush=True)
    return row


def validate_entry(tree, result, guard):
    if tests(tree, guard) != result["inventory"]:
        raise ValueError("Modified Tcl files")
    if data.digest((tree / guard.file).read_bytes()) != result["after"]:
        raise ValueError("Modified experiment source")
    for k, sha in result["artifacts"].items():
        f = tree / k
        if f.is_symlink() or data.digest(f.read_bytes()) != sha:
            raise ValueError(f"Modified artifact {k}")
    binary = tree.parent / (tree.name + ".bin")
    if binary.is_symlink() or data.digest(binary.read_bytes()) != result["artifacts"]["runner"]:
        raise ValueError("Unexpected copy of timed driver")


def compile_all(args):
    sdk = build.sdk(args.data, False)
    inputs = {s["name"]: f for s, f in data.fixtures(data.acquire(args.data))}
    records = {}
    for name, (spec, log) in roster(args.root).items():
        trial.check(args.original / name, spec, log)
        records[name] = {arm: compile_one(args, arm, spec, log, inputs[name], sdk) for arm in ARMS}
        args.out.mkdir(parents=True, exist_ok=True)
        target = args.out / (name + ".diff")
        raw = (args.cache / name / "change.diff").read_bytes()
        if target.exists() and target.read_bytes() != raw:
            raise ValueError("Earlier patch differs")
        if not target.exists():
            target.write_bytes(raw)
        saved = args.out / (name + ".inputs.gz")
        original = (args.cache / name / "candidate" / source.GUARDS[name].file).read_bytes()
        if saved.exists() and gzip.decompress(saved.read_bytes()) != original:
            raise ValueError("Source cache inconsistent")
        if not saved.exists():
            saved.write_bytes(gzip.compress(original, mtime=0))
    validate(args.root, args.out, records)
    data.save(args.out / "build.json", records)


def validate(root, out, records):
    sources = signature(root)
    cases = roster(root)
    if records.keys() != cases.keys():
        raise ValueError("Missing build")
    for name, (_, log) in cases.items():
        rows = records[name]
        if set(rows) != set(ARMS):
            raise ValueError("Incomplete build records")
        guard = source.GUARDS[name]
        with gzip.open(out / (name + ".inputs.gz"), "rb") as f:
            original = f.read()
        patch = (out / (name + ".diff")).read_bytes()
        if patch.decode() != guard.patch(original):
            raise ValueError("Different patch")
        if rows["candidate"]["inventory"] != rows["guard"]["inventory"]:
            raise ValueError("Different tests")
        for arm, r in rows.items():
            raw = original if arm == "candidate" else guard.apply(original)
            if (
                r["name"] != name
                or r["arm"] != arm
                or r["source"] != sources
                or r["before"] != guard.sha
                or r["after"] != data.digest(raw)
                or r["patch"] != data.digest(patch)
                or not r["inventory"]
                or set(r["artifacts"]) != {"runner", "testfixture", "sqlite3.c", "sqlite3.h"}
            ):
                raise ValueError("Different guard, coverage or source")
        for k, v in baseline(log).items():
            if rows["candidate"]["artifacts"][k] != v:
                raise ValueError("Mismatched original fingerprint")
        for k in ["runner", "sqlite3.c", "testfixture"]:
            if rows["candidate"]["artifacts"][k] == rows["guard"]["artifacts"][k]:
                raise ValueError("No executable difference")


def check(root, out):
    records = json.loads((out / "build.json").read_text())
    validate(root, out, records)
    return records


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    options(cli)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        compile_all(args)
    report = check(args.root, args.out)
    print("Verified builds", {k: len(v["guard"]["inventory"]) for k, v in report.items()})
