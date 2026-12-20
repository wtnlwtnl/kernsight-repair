"""Finite answer checks for two historical guards, on the optimized driver executables."""

from __future__ import annotations

import argparse
import gzip
import json
import tempfile
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import dbregress_behavior as behavior
import dbregress_data as data
import dbregress_examples as examples
import dbregress_trial as trial
import guarded_build as build

from kernsight import sql_boundaries, sql_checks
from kernsight.sql_guards import LEFT, MINMAX


def stamp(args):
    paths = (
        Path(__file__),
        Path(behavior.__file__),
        Path(examples.__file__),
        Path(sql_checks.__file__),
        Path(sql_boundaries.__file__),
        Path(trial.__file__),
        args.out / "build.json",
    )
    return {p.name: data.digest(p.read_bytes()) for p in paths}


def boundary(name, spec, stage, directory):
    if name == LEFT:
        expected = [(i, i) for i in range(996, 1001)]
    elif name == MINMAX:
        expected = [(1,)]
    else:
        raise ValueError("Unknown boundary")
    rows = expected * spec["repeats"]
    return sql_checks.Check(
        "original",
        stage,
        (directory / "setup").read_text(),
        (directory / stage).read_text(),
        spec["repeats"],
        len(rows),
        sql_checks.digest(rows),
    )


def schedule(args, records, execute):
    for name, (spec, log) in build.roster(args.root).items():
        original = (args.original / name).resolve()
        new = (args.cache / name).resolve()
        if execute:
            trial.check(original, spec, log)
            for arm, row in records[name].items():
                build.validate_entry(new / arm, row, build.source.GUARDS[name])
        versions = {k: (original, f) for k, f in log["versions"].items()}
        versions.update({k: (new, k + ".bin") for k in records[name]})
        for group, suite in [
            ("example", examples.EXAMPLES[name].checks()),
            ("published", data.STAGES),
            ("previous", sql_checks.sql_checks()),
            ("directed", sql_boundaries.probes(name)),
        ]:
            tags = set()
            for test in suite:
                if group == "published":
                    # Archive no copies of third-party SQL. Commit to its two
                    # exact file hashes in the original archive instead.
                    key = [
                        name,
                        group,
                        "original",
                        test,
                        data.signature(
                            [
                                spec["fixtures"]["setup"],
                                spec["fixtures"][test],
                                spec["repeats"],
                            ]
                        ),
                    ]
                    if execute:
                        check = boundary(name, spec, test, original)
                    else:
                        rows = (
                            [(i, i) for i in range(996, 1001)] if name == LEFT else [(1,)]
                        ) * spec["repeats"]
                        check = sql_checks.Check(
                            "original",
                            test,
                            "",
                            "",
                            spec["repeats"],
                            len(rows),
                            sql_checks.digest(rows),
                        )
                else:
                    check = test
                    key = [name, group, check.group, check.label, data.signature(asdict(test))]
                tag = tuple(key[2:4])
                if tag in tags:
                    raise ValueError("Repeated check")
                tags.add(tag)
                yield key, versions, check


def collect(args, builds):
    journal = args.out / "queries.jsonl"
    marker = args.out / "query-inputs.json"
    archive = args.out / "queries.jsonl.gz"
    if archive.exists() or not args.resume and (marker.exists() or journal.exists()):
        raise FileExistsError("Existing run, use --resume only after an interruption")
    if args.resume and (not marker.exists() or not journal.exists()):
        raise ValueError("No input marker or missing journal")
    data.save(marker, stamp(args))
    lines = journal.read_text().splitlines() if journal.exists() else []
    if lines and not journal.read_bytes().endswith(b"\n"):
        raise ValueError("Incomplete last record")
    with tempfile.TemporaryDirectory(dir=args.cache) as d, journal.open("a") as f:
        fixture = Path(d).resolve()
        for i, (key, versions, check) in enumerate(schedule(args, builds, True), 1):
            if i <= len(lines):
                saved, answers = json.loads(lines[i - 1])
                if key != saved or versions.keys() != answers.keys():
                    raise ValueError("Different schedule")
                continue
            (fixture / "setup").write_text(check.setup)
            (fixture / "query").write_text(check.query)
            answers = {
                k: behavior.execute(folder, binary, fixture, check)
                for k, (folder, binary) in versions.items()
            }
            f.write(json.dumps([key, answers], allow_nan=False, separators=(",", ":")) + "\n")
            f.flush()
            if i % 50 == 0:
                print(i, key[0], key[1], flush=True)
        if i < len(lines):
            raise ValueError("Journal exceeds scheduled checks")
    with archive.open("xb") as f:
        f.write(gzip.compress(journal.read_bytes(), mtime=0))


def analyze(args, builds):
    if stamp(args) != json.loads((args.out / "query-inputs.json").read_text()):
        raise ValueError("Query source changed")
    cases = {}
    with gzip.open(args.out / "queries.jsonl.gz", "rt") as f:
        for (key, versions, check), (label, answers) in zip(
            schedule(args, builds, False), map(json.loads, f), strict=True
        ):
            if key != label or versions.keys() != answers.keys():
                raise ValueError("Wrong query or version")
            name, group, _, _, _ = key
            row = cases.setdefault(name, {"checks": {}, "example": {k: {} for k in versions}})
            panel = row["checks"].setdefault(
                group, {v: {"status": Counter(), "exceptions": [], "veto": []} for v in versions}
            )
            behavior.record(panel, check, answers)
            if group == "example":
                for arm, answer in answers.items():
                    row["example"][arm][check.label] = answer
    for name, row in cases.items():
        row["example"] = {
            k: examples.infer(examples.EXAMPLES[name], v) for k, v in row["example"].items()
        }
        target = "2" if name == MINMAX else "NULL"
        row["replicated"] = row["example"]["1"] == target and row["example"]["candidate"] == "1"
        row["totals"] = {
            k: dict(sum((p[k]["status"] for p in row["checks"].values()), Counter()))
            for k in row["example"]
        }
        row["novel"] = {
            k: sum(len(p[k]["veto"]) for p in row["checks"].values()) for k in row["example"]
        }
        row["all_guard_answers"] = set(row["totals"]["guard"]) == {"pass"}
    return cases


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    build.options(cli)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--resume", action="store_true")
    group.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    builds = build.check(args.root, args.out)
    if not args.verify:
        collect(args, builds)
    doc = analyze(args, builds)
    path = args.out / "queries.json"
    if args.verify:
        if doc != json.loads(path.read_text()):
            raise ValueError("Query outcomes differ")
    else:
        data.save(path, doc)
    for name, row in doc.items():
        print(name, row["example"], row["totals"], row["novel"])
