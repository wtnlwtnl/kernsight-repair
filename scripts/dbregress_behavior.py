"""Exercise the timed native binaries on independent integer/null oracles."""

from __future__ import annotations

import argparse
import gzip
import json
import subprocess
import tempfile
from collections import Counter
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

import dbregress_build as native
import dbregress_data as data
import dbregress_trial as trial

from kernsight import sql_checks

FILES = ("sources.json", "build.json", "study.json")


@lru_cache(maxsize=8)
def suite(name):
    if name in ("sqlite_driver.c", "sqlite_compatible_driver.c"):
        return tuple(sql_checks.sql_checks())
    if name == "sqlite_insert_driver.c":
        return tuple(sql_checks.inserts())
    if name == "sqlite_size_hint_driver.c":
        return ()
    raise ValueError("Unknown driver interface")


def execute(directory, executable, fixture, v):
    cmd = [
        *native.isolate(),
        "--ro-bind",
        directory,
        "/task",
        "--ro-bind",
        fixture,
        "/inputs",
        "--chdir",
        "/tmp",
        "--",
        "/task/" + executable,
        "/inputs/setup",
        "/inputs/query",
        str(v.repeats),
    ]
    try:
        r = subprocess.run(
            cmd, env=native.variables(), check=False, capture_output=True, timeout=15
        )
    except subprocess.TimeoutExpired:
        return {"exit": None, "message": "timeout"}
    if r.returncode:
        if b"bwrap:" in r.stderr:
            raise RuntimeError(r.stderr[-350:])
        return {"exit": r.returncode, "message": r.stderr.decode("utf8", "replace")[-500:]}
    doc = json.loads(r.stdout)
    if type(doc.get("rows")) is not int or not isinstance(doc.get("digest"), str):
        raise ValueError("Incomplete driver response")
    return {"exit": 0, "raw": doc}


def check_stamp(root):
    paths = [root / k for k in FILES] + [
        Path(k)
        for k in (__file__, trial.__file__, native.__file__, data.__file__, sql_checks.__file__)
    ]
    return {p.name: data.digest(p.read_bytes()) for p in paths}


def jobs(root):
    for spec, build in trial.roster(root):
        name = spec["name"]
        tests = suite(Path(spec["driver"]).name)
        if len({(t.group, t.label) for t in tests}) != len(tests):
            raise ValueError("Duplicate test labels")
        for t in tests:
            info = [name, t.group, t.label, data.signature(asdict(t))]
            yield spec, build, t, info


def trial_run(root, cache, resume):
    out = root / "behavior.jsonl.gz"
    temp = root / "behavior.jsonl"
    stamp = root / "behavior-input.json"
    if out.exists():
        raise FileExistsError("Use --verify or a new output")
    if not resume:
        if stamp.exists() or temp.exists():
            raise FileExistsError("Existing study. Use --resume for completed rows")
        data.save(stamp, check_stamp(root))
    if check_stamp(root) != json.loads(stamp.read_text()):
        raise ValueError("Source or cases changed")
    seen = set()
    previous = temp.read_text().splitlines() if temp.exists() else []
    if previous and not temp.read_bytes().endswith(b"\n"):
        raise ValueError("Incomplete last entry. Inspect the original journal")
    with tempfile.TemporaryDirectory(dir=cache) as d, temp.open("a") as f:
        fixture = Path(d).resolve()
        count = 0
        for spec, build, t, info in jobs(root):
            name = spec["name"]
            folder = (cache / name).resolve()
            if name not in seen:
                trial.check(folder, spec, build)
                print("checking", name, len(build["versions"]), "variants", flush=True)
                seen.add(name)
            if count < len(previous):
                key, answers = json.loads(previous[count])
                if key != info or set(answers) != set(build["versions"]):
                    raise ValueError("Changed test journal")
            else:
                (fixture / "setup").write_text(t.setup)
                (fixture / "query").write_text(t.query)
                answers = {
                    a: execute(folder, exe, fixture, t) for a, exe in build["versions"].items()
                }
                f.write(json.dumps([info, answers], allow_nan=False, separators=(",", ":")) + "\n")
                f.flush()
            count += 1
        if count < len(previous):
            raise ValueError("Unexpected trailing queries")
    with out.open("xb") as f:
        f.write(gzip.compress(temp.read_bytes(), mtime=0))


def classify(v, test):
    if v["exit"] is None:
        return "timeout"
    if v["exit"] != 0:
        return "error"
    raw = v["raw"]
    return "pass" if (raw["rows"], raw["digest"]) == (test.count, test.digest) else "different"


def record(buckets, t, answers):
    status = {arm: classify(v, t) for arm, v in answers.items()}
    valid = status["candidate"] == "pass"
    for arm, code in status.items():
        entry = buckets[arm]
        entry["status"][code] += 1
        if code != "pass":
            entry["exceptions"].append([t.group, t.label, code])
        if code == "different" and valid:
            entry["veto"].append([t.group, t.label])


def analyze(root):
    if check_stamp(root) != json.loads((root / "behavior-input.json").read_text()):
        raise ValueError("Unknown source")
    selected = {
        r["name"]: str(r["nominee"])
        for r in json.loads((root / "study.json").read_text())["cases"]
        if r["supported"]
    }
    cases = {}
    summary = Counter()
    with gzip.open(root / "behavior.jsonl.gz", "rt") as f:
        for (spec, build, t, info), (actual, answers) in zip(
            jobs(root), map(json.loads, f), strict=True
        ):
            if actual != info or sorted(answers) != sorted(build["versions"]):
                raise ValueError("Mismatched study record")
            name = spec["name"]
            if name not in cases:
                cases[name] = {
                    "tests": 0,
                    "arms": {
                        k: {"status": Counter(), "exceptions": [], "veto": []} for k in answers
                    },
                }
            cases[name]["tests"] += 1
            summary["launches"] += len(answers)
            record(cases[name]["arms"], t, answers)
    for spec, build in trial.roster(root):
        name = spec["name"]
        if name not in cases:
            if suite(Path(spec["driver"]).name):
                raise ValueError("Missing evaluation")
            cases[name] = {"tests": 0, "arms": {}}
        case = cases[name]
        n = case["tests"]
        summary["cases"] += 1
        summary["eligible"] += int(n > 0)
        summary["tests"] += n
        for row in case["arms"].values():
            if sum(row["status"].values()) != n:
                raise ValueError("Unbalanced assessment")
            summary.update(row["status"])
        if name in selected:
            summary["selected"] += 1
            k = selected[name]
            case["proposal"] = k
            if n and case["arms"][k]["veto"]:
                outcome = "veto"
            elif n and all(case["arms"][m]["status"]["pass"] == n for m in ("candidate", k)):
                outcome = "preserved"
            else:
                outcome = "inconclusive"
            summary["selected_" + outcome] += 1
            case["outcome"] = outcome
    return {"totals": dict(summary), "cases": cases}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/dbregress"))
    cli.add_argument("--cache", type=Path, default=Path("runs/dbregress-bin"))
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--resume", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        trial_run(args.out, args.cache, args.resume)
    result = analyze(args.out)
    path = args.out / "behavior.json"
    if args.verify:
        if result != json.loads(path.read_text()):
            raise ValueError("Changed query checks")
    else:
        data.save(path, result)
    print(result["totals"])
