"""Rebuild the same MIN/MAX Tcl panel with two capabilities available to the parser."""

from __future__ import annotations

import argparse
import gzip
import json
import tempfile
from collections import Counter
from pathlib import Path

import dbregress_build as native
import dbregress_data as data
import dbregress_tests as tcl
import guarded_build as build

from kernsight.sql_guards import GUARDS, MINMAX

FLAGS = ("-DSQLITE_ENABLE_STAT4", "-DSQLITE_ENABLE_UPDATE_DELETE_LIMIT")
MISSING = {
    "test/whereJ.test",
    "test/wherelfault.test",
    "test/wherelimit.test",
    "test/wherelimit2.test",
}


def inputs(out):
    return {
        "flags": list(FLAGS),
        "source": {
            p.name: data.digest(p.read_bytes())
            for p in (
                Path(__file__),
                Path(tcl.__file__),
                out / "build.json",
                out / "tests.json",
            )
        },
    }


def compile_and_run(args, spec, arm, old, sdk):
    with tempfile.TemporaryDirectory(dir=args.cache) as path:
        tree = Path(path).resolve()
        native.restore(args.data, spec, "candidate", tree)
        guard = GUARDS[MINMAX]
        edited = tree / guard.file
        if arm == "guard":
            edited.write_bytes(guard.apply(edited.read_bytes()))
        src = data.digest(edited.read_bytes())
        if src != old["after"]:
            raise ValueError("Different engine source")
        configure = native.build_steps(spec)[0]
        targets = ["make", "-j1", "OPTS=" + " ".join(FLAGS), "testfixture"]
        for command in (configure, targets):
            result = native.build_cmd(tree, sdk, *command, timeout=600)
            if result.returncode:
                raise ValueError(result.stderr[-2700:])
        inventory = build.tests(tree, guard)
        if inventory != old["inventory"]:
            raise ValueError("Different tests")
        evidence = {}
        for tool in ("lemon", "testfixture"):
            lines = [
                line
                for line in result.stdout.decode("utf8", "replace").splitlines()
                if all(flag in line for flag in FLAGS) and tool in line
            ]
            if not lines:
                raise ValueError("Compiler log missing a required option")
            evidence[tool] = lines[-1]
        hashes = {p: data.digest((tree / p).read_bytes()) for p in ("sqlite3.c", "testfixture")}
        answers = {test: tcl.execute(tree, test) for test in inventory}
        return {
            "options": inputs(args.out),
            "engine": src,
            "inventory": inventory,
            "build": hashes,
            "commands": evidence,
            "answers": answers,
        }


def collect(args, records):
    data.acquire(args.data)
    sdk = native.sdk(args.data, False)
    spec, _ = build.roster(args.root)[MINMAX]
    args.cache.mkdir(exist_ok=True, parents=True)
    raw = {}
    for arm in build.ARMS:
        memo = args.cache / ("options-" + arm + ".json")
        if not memo.exists():
            data.save(memo, compile_and_run(args, spec, arm, records[arm], sdk))
        raw[arm] = json.loads(memo.read_text())
        print(arm, len(raw[arm]["answers"]), flush=True)
    return raw


def compare(records, observed, previous, stamp):
    if set(observed) != set(build.ARMS) or set(previous) != set(records["candidate"]["inventory"]):
        raise ValueError("Missing binding or reference")
    if {k for k, v in previous.items() if v["comparison"] == "no-comparator"} != MISSING:
        raise ValueError("The omitted files changed")
    for arm, r in records.items():
        new = observed[arm]
        if (
            new["options"] != stamp
            or new["engine"] != r["after"]
            or new["inventory"] != r["inventory"]
            or new["answers"].keys() != r["inventory"].keys()
            or any(new["build"][k] == r["artifacts"][k] for k in ("sqlite3.c", "testfixture"))
            or set(new["commands"]) != {"lemon", "testfixture"}
            or not all(flag in line for flag in FLAGS for line in new["commands"].values())
        ):
            raise ValueError("Unexpected source, compiler input or panel")
    details = {}
    summary = Counter()
    for name, orig in previous.items():
        items = {k: tcl.classify(v["answers"][name]) for k, v in observed.items()}
        code = tcl.assess(items["candidate"], items["guard"])
        summary[code] += 1
        details[name] = {
            **items,
            "comparison": code,
            "previous": orig["comparison"],
            "different_coverage": items["candidate"]["order"] != orig["candidate"]["order"],
        }
    return {
        "outcomes": dict(summary),
        "files": details,
        "named": {arm: sum(v[arm]["named_passes"] for v in details.values()) for arm in build.ARMS},
        "newly_exercised": {
            arm: sum(details[t][arm]["named_passes"] for t in MISSING) for arm in build.ARMS
        },
        "changed": sum(r["different_coverage"] for r in details.values()),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    build.options(cli)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    records = build.check(args.root, args.out)[MINMAX]
    prior = json.loads((args.out / "tests.json").read_text())[MINMAX]["results"]
    archive = args.out / "options.json.gz"
    if not args.verify:
        rows = collect(args, records)
        with archive.open("xb") as f:
            f.write(gzip.compress(json.dumps(rows, sort_keys=True).encode(), mtime=0))
    with gzip.open(archive, "rt") as f:
        report = compare(records, json.load(f), prior, inputs(args.out))
    target = args.out / "options.json"
    if args.verify:
        if report != json.loads(target.read_text()):
            raise ValueError("Outcome mismatch")
    else:
        data.save(target, report)
    print({k: v for k, v in report.items() if k != "files"})
