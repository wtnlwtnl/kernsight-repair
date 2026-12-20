"""Run the frozen Tcl panels on the installing and guarded revisions."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

import dbregress_data as data
import dbregress_tests as tcl
import guarded_build as build


def stamp(out):
    return {
        p.name: data.digest(p.read_bytes())
        for p in (Path(__file__), Path(tcl.__file__), out / "build.json")
    }


def run(args, builds):
    folder = args.cache / "tcl"
    raw = {}
    for case, records in builds.items():
        target = folder / case
        target.mkdir(parents=True, exist_ok=True)
        testdir = {}
        for arm, r in records.items():
            tree = (args.cache / case / arm).resolve()
            build.validate_entry(tree, r, build.source.GUARDS[case])
            testdir[arm] = tree
        raw[case] = {}
        for i, test in enumerate(sorted(records["candidate"]["inventory"])):
            assert test.startswith("test/") and Path(test).parent == Path("test")
            entry = target / (Path(test).name + ".json")
            meta = {"script": test, "inputs": stamp(args.out)}
            if entry.exists():
                item = json.loads(entry.read_text())
                if any(item[k] != v for k, v in meta.items()):
                    raise ValueError("Modified test inventory or binary")
            else:
                order = build.ARMS if i % 2 == 0 else build.ARMS[::-1]
                responses = {k: tcl.execute(testdir[k], test) for k in order}
                item = {**meta, "answers": responses}
                data.save(entry, item)
            raw[case][test] = item
            print(
                case,
                test,
                [tcl.classify(item["answers"][k])["status"] for k in build.ARMS],
                flush=True,
            )
    return raw


def audit(out, builds, log):
    if log.keys() != builds.keys():
        raise ValueError("Unexpected case")
    inputs = stamp(out)
    results = {}
    for case, records in builds.items():
        if log[case].keys() != records["candidate"]["inventory"].keys():
            raise ValueError("Missing or extra script")
        rows = {}
        totals = Counter()
        for test, row in log[case].items():
            if (
                row["script"] != test
                or row["inputs"] != inputs
                or set(row["answers"]) != set(build.ARMS)
            ):
                raise ValueError("Mismatched test")
            values = {k: tcl.classify(v) for k, v in row["answers"].items()}
            comparison = tcl.assess(values["candidate"], values["guard"])
            totals[comparison] += 1
            rows[test] = {**values, "comparison": comparison}
        results[case] = {
            "scripts": len(rows),
            "results": rows,
            "named": {k: sum(row[k]["named_passes"] for row in rows.values()) for k in build.ARMS},
            "outcomes": dict(totals),
        }
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    build.options(cli)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    builds = build.check(args.root, args.out)
    records = args.out / "tests.json.gz"
    if not args.verify:
        raw = run(args, builds)
        with records.open("xb") as f:
            f.write(gzip.compress(json.dumps(raw, sort_keys=True).encode(), mtime=0))
    with gzip.open(records, "rt") as f:
        stats = audit(args.out, builds, json.load(f))
    dest = args.out / "tests.json"
    if args.verify:
        if stats != json.loads(dest.read_text()):
            raise ValueError("Different Tcl outcomes")
    else:
        data.save(dest, stats)
    for name, row in stats.items():
        print(name, row["scripts"], row["named"], row["outcomes"])
