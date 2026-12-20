"""Reconstruct every timing and operation-count vote and retain the answer/test vetoes."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from statistics import median

import dbregress_data as data
import dbregress_trial as prior
import guarded_build as build
import guarded_queries
import guarded_tests
import guarded_trial as trial

from kernsight import retention as rules

FIELDS = ("time", "vm_steps")


def value(result, op, timeout):
    spec = {"expected": {"digest": op.digest, "rows": op.count}, "timeout": timeout}
    if prior.valid(spec, op.label, result):
        return "valid"
    return result["status"] if result["status"] != "ok" else "different"


def timing(args):
    roster = build.roster(args.root)
    records = {}
    counts = {case: Counter() for case in roster}
    for key, op, reading in trial.results(args):
        name, phase, index, arm, stage, _ = key
        status = value(reading, op, roster[name][0]["timeout"])
        counts[name][status] += 1
        row = records.setdefault((name, phase, index), {}).setdefault(arm, {})
        if stage in row:
            raise ValueError("Repeated operation")
        row[stage] = reading if status == "valid" else None
    return records, counts


def measure(costs, key):
    out = {}
    for arm, ops in costs.items():
        if set(ops) != set(rules.STAGES):
            raise ValueError("Missing operation")
        pair = []
        for label in rules.STAGES:
            result = ops[label]
            if result is None or result.get(key) is None:
                return None
            pair.append(result[key])
        out[arm] = rules.Cost(*pair)
    return out


def ratios(pairs):
    return [median(x) for x in zip(*pairs, strict=True)]


def summarize(case, phase, rows):
    group = rules.conjunction(case, phase, rows)
    group["votes"] = [rules.contrasts(case, m) if m is not None else None for m in rows]
    valid = [r for r in rows if r is not None]
    group["versions"] = {}
    if not valid:
        return group
    for arm in rules.VERSIONS[case]:
        flags = [rules.meets(r["base"], r["candidate"], r[arm]) for r in valid]
        group["versions"][arm] = {
            "median": ratios(r[arm].components() for r in valid),
            "installed_over_arm": ratios(
                tuple(
                    x / y
                    for x, y in zip(r["candidate"].components(), r[arm].components(), strict=True)
                )
                for r in valid
            ),
            "votes": {
                k: sum(getattr(f, k) for f in flags)
                for k in (
                    "saving",
                    "job",
                    "recovery_stage",
                    "retained_stage",
                    "recovery",
                    "retention",
                )
            },
        }
    return group


def integrity(query, tests):
    current = query["checks"]["directed"]["guard"]
    errors = {k: v for k, v in query["totals"]["guard"].items() if k != "pass"}
    preserved = tests["outcomes"] == {"preserved": tests["scripts"]} and tests["scripts"] > 0
    directed = set(current["status"]) == {"pass"}
    return {
        "A_excluded": query["replicated"],
        "guard_example_correct": query["example"]["guard"] == "1",
        "new_query_mismatches": query["novel"]["guard"],
        "all_query_exceptions": errors,
        "directed_pass": directed,
        "suite_preserved": preserved,
        "finite_pass": preserved and not errors and directed,
    }


def study(args):
    import gzip

    builds = build.check(args.root, args.out)
    with gzip.open(args.out / "tests.json.gz", "rt") as f:
        tests = guarded_tests.audit(args.out, builds, json.load(f))
    answers = guarded_queries.analyze(args, builds)
    for name, record in [("tests", tests), ("queries", answers)]:
        if record != json.loads((args.out / (name + ".json")).read_text()):
            raise ValueError("Inconsistent functional record")
    records, counts = timing(args)
    cases = {}
    for name, versions in rules.VERSIONS.items():
        rows = {"launches": dict(counts[name]), "integrity": integrity(answers[name], tests[name])}
        for metric in FIELDS:
            phases = {}
            for phase, (n, _) in rules.PHASES.items():
                batch = []
                for i in range(n):
                    item = records[name, phase, i]
                    if set(item) != set(versions):
                        raise ValueError("Missing version")
                    batch.append(measure(item, metric))
                phases[phase] = summarize(name, phase, batch)
            rows[metric] = phases
        rows["timing_supported"] = rows["integrity"]["A_excluded"] and all(
            row["conjunction"] for row in rows["time"].values()
        )
        rows["all_checks_supported"] = rows["timing_supported"] and rows["integrity"]["finite_pass"]
        cases[name] = rows
    return cases


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    build.options(cli)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    report = study(args)
    path = args.out / "study.json"
    if args.verify:
        if json.loads(path.read_text()) != report:
            raise ValueError("Changed timing conclusions")
    else:
        data.save(path, report)
    for name, rec in report.items():
        print(name, rec["launches"], rec["integrity"])
        for key in FIELDS:
            for phase, row in rec[key].items():
                print(key, phase, row["support"], "joint", row["joint"])
