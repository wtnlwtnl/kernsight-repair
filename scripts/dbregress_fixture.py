"""Separate FTS3 fixture rerun with the test module already present in main.mk."""

from __future__ import annotations

import argparse
import gzip
import json
import tempfile
from pathlib import Path

import dbregress_build as build
import dbregress_data as data
import dbregress_tests as checks
import dbregress_trial as trial

NAME = "fts3-matchinfo-c95994"
SOURCE = "src/test_superlock.c"
DECLARATION = b"const char *sqlite3ErrStr(int);"
WRAPPER = DECLARATION + b'\n#include "src/test_superlock.c"\n'
TEMPLATE = "fe84c2f9aff133d8aacc9301a56204cd2ff3a9fb461700052292e465c56159c6"
KEYS = ("candidate", "base", "1")


def add_module(tree):
    source = (tree / SOURCE).read_bytes()
    name = b"$(TOP)/" + SOURCE.encode()
    first = b"TESTSRC = \\\n"
    makefile = tree / "Makefile"
    raw = makefile.read_bytes()
    if (
        data.digest((tree / "Makefile.in").read_bytes()) != TEMPLATE
        or DECLARATION not in (tree / "src/sqliteInt.h").read_bytes().splitlines()
        or b"sqlite3ErrStr(rc)" not in source
        or DECLARATION in source
        or name in raw
        or raw.count(first) != 1
        or name not in (tree / "main.mk").read_bytes()
        or b"SqliteSuperlock_Init" not in source
        or b"SqliteSuperlock_Init" not in (tree / "src/tclsqlite.c").read_bytes()
    ):
        raise ValueError("Unexpected FTS3 build configuration")
    with (tree / "fixture-decl.c").open("xb") as target:
        target.write(WRAPPER)
    updated = raw.replace(first, first + b"  fixture-decl.c" + b" \\\n")
    makefile.write_bytes(updated)
    return {
        "before": data.digest(raw),
        "after": data.digest(updated),
        "module": data.digest(source),
        "wrapper": data.digest(WRAPPER),
    }


def entries(root):
    original = json.loads(gzip.decompress((root / "tests.json.gz").read_bytes()))[NAME]
    spec, log = next((a, v) for a, v in trial.roster(root) if a["name"] == NAME)
    for key in KEYS:
        label = log["versions"][key]
        entry = next(v for v in log["builds"] if v["key"] == label)
        report = original[label]
        if (
            report["build"]["ok"]
            or "undefined reference to \x60SqliteSuperlock_Init"
            not in report["build"]["diagnostic"]
        ):
            raise ValueError("Unexpected original failure")
        yield key, entry, spec, report["input"]["candidate_tests"]


def prepare(opts):
    sdk = build.sdk(opts.data, False)
    opts.cache.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for key, entry, spec, inventory in entries(opts.out):
        tests = checks.fixtures(opts.data, opts.cache, spec)
        if inventory != {n: data.digest(b) for n, b in tests.items()}:
            raise ValueError("Test input mismatch")
        with tempfile.TemporaryDirectory(dir=opts.cache) as temp:
            tree = Path(temp).resolve()
            build.restore(opts.data, spec, entry["role"], tree, entry["units"])
            for f, code in tests.items():
                (tree / f).write_bytes(code)
            command = build.build_steps(spec)[0]
            build.build_cmd(tree, sdk, *command, timeout=600).check_returncode()
            extra = add_module(tree)
            made = build.build_cmd(tree, sdk, "make", "-j1", "testfixture", timeout=600)
            if made.returncode:
                print(made.stdout[-2500:].decode("utf8", "replace"), flush=True)
                print(made.stderr.decode("utf8", "replace"), flush=True)
                made.check_returncode()
            sha = data.digest((tree / "sqlite3.c").read_bytes())
            if sha != entry["artifacts"]["sqlite3.c"]:
                raise ValueError("Different amalgamation")
            if any((tree / k).read_bytes() != v for k, v in tests.items()):
                raise ValueError("Changed tests")
            outputs[key] = {
                "input": checks.spec_id(spec, entry, inventory),
                "amalgamation": sha,
                "source": data.digest(Path(__file__).read_bytes()),
                "test_only": extra,
                "binary": data.digest((tree / "testfixture").read_bytes()),
                "response": {n: checks.execute(tree, n) for n in tests},
            }
        print(
            key,
            [checks.classify(r)["status"] for r in outputs[key]["response"].values()],
            flush=True,
        )
    return outputs


def compare(root, rows):
    if set(rows) != set(KEYS):
        raise ValueError("Incomplete FTS3 rerun")
    report = {}
    for key, entry, spec, files in entries(root):
        r = rows[key]
        if (
            r["input"] != checks.spec_id(spec, entry, files)
            or r["amalgamation"] != entry["artifacts"]["sqlite3.c"]
            or r["source"] != data.digest(Path(__file__).read_bytes())
            or set(r["response"]) != set(files)
            or r["test_only"]["before"] == r["test_only"]["after"]
            or r["test_only"]["wrapper"] != data.digest(WRAPPER)
        ):
            raise ValueError("Source or coverage changed")
        results = {f: checks.classify(t) for f, t in r["response"].items()}
        report[key] = {"tests": results}
        report[key]["comparisons"] = {
            f: checks.assess(report["candidate"]["tests"][f], v) for f, v in results.items()
        }
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    build.options(cli)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    stored = args.out / "fts3-fixture.json"
    if not args.verify:
        if stored.exists():
            raise FileExistsError("Use --verify on an existing rerun")
        raw = prepare(args)
        data.save(stored, {"rows": raw, "result": compare(args.out, raw)})
    record = json.loads(stored.read_text())
    if compare(args.out, record["rows"]) != record["result"]:
        raise ValueError("Different fixture outcomes")
    print({k: v["comparisons"] for k, v in record["result"].items()})
