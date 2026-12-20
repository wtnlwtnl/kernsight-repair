"""Post-hoc deletion audit of every benchmark in each constructed suite."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from itertools import product
from pathlib import Path
from statistics import median

import bench_data as data
import bench_study as main
from pairing_study import METHODS, finish

from kernsight import agreement, deadlines


def supported(r, tag):
    return "confirm" in r and min(r[p][tag]["level"] for p in ("confirm", "assess")) > 0


def proposal(row, width):
    return deadlines.Rule(width, row["mask"], tuple(map(tuple, row["cases"])))


def changes(groups, full):
    for env, suite, family in product(data.ENVS, data.SUITES, data.FAMILIES):
        variants = [groups[env, suite, v] for v in data.FAMILIES[family]]
        names = sorted(variants[0])
        for i, name in enumerate(names):
            keep = tuple(j for j in range(len(names)) if j != i)
            square = [list(zip(*(s[names[j]] for j in keep), strict=True)) for s in variants]
            for d in range(4):
                old = full[env, suite, family, d]
                result = main.decision(square, d)
                summary = {
                    "env": env,
                    "suite": suite,
                    "family": family,
                    "deployed": d,
                    "removed": name,
                }
                witness = None
                if "mask" in old and "mask" in result:
                    witness = agreement.disagreement(
                        proposal(old, len(names)), proposal(result, len(keep)), keep
                    )
                summary["support"] = {}
                for tag in METHODS:
                    was = supported(old, tag)
                    now = supported(result, tag)
                    status = (
                        ("same" if witness is None else "different")
                        if was and now
                        else ("lost" if was else "new" if now else "neither")
                    )
                    summary["support"][tag] = status
                yield summary | {"counterexample": witness, "decision": result}


def ratios(groups):
    """Summarize extreme printed medians, with no claimed mechanism or corrections."""
    rows = []
    for env, suite in product(data.ENVS, data.SUITES):
        for name in sorted(groups[env, suite, "base"]):
            center = {v: median(groups[env, suite, v][name]) for v in data.OPTIONS}
            key = max(center, key=center.get)
            values = groups[env, suite, key][name]
            rows.append(
                {
                    "env": env,
                    "suite": suite,
                    "program": name,
                    "high": key,
                    "low": min(center, key=center.get),
                    "ratio": max(center.values()) / min(center.values()),
                    "range_ns": [min(values), max(values)],
                    "medians_ns": center,
                }
            )
    return sorted(rows, key=lambda v: -v["ratio"])


def study(source):
    with gzip.open(source / "decisions.jsonl.gz", "rt") as f:
        records = [json.loads(q) for q in f]
    full = {
        (r["env"], r["suite"], r["family"], r["deployed"]): r
        for r in records
        if r["program"] is None and "deployed" in r
    }
    if len(full) != 200:
        raise ValueError("Missing full-suite results")
    groups = data.verify(data.read(source))
    audits = list(changes(groups, full))
    by_env = {}
    for env in data.ENVS:
        subset = [q for q in audits if q["env"] == env]
        if len(subset) != 528:
            raise ValueError("Incomplete omit-one design")
        report = {}
        for tag in METHODS:
            groups_with_losses = set()
            groups_with_difference = set()
            full_nonconstant = 0
            for q in subset:
                key = (q["env"], q["suite"], q["family"], q["deployed"])
                verdict = q["support"][tag]
                if verdict == "lost":
                    groups_with_losses.add(key)
                if verdict == "different":
                    groups_with_difference.add(key)
                full_nonconstant += int(
                    supported(q["decision"], tag) and bool(q["decision"]["cases"])
                )
            report[tag] = {
                "changes": dict(Counter(q["support"][tag] for q in subset)),
                "affected_full_jobs": len(groups_with_losses),
                "different_full_jobs": len(groups_with_difference),
                "nonconstant_reduced": full_nonconstant,
            }
        by_env[env] = report
    sums = sum(
        r["decision"][stage]["conditions"]
        for r in audits
        if "confirm" in r["decision"]
        for stage in ("confirm", "assess")
    )
    return {"conditions": sums, "by_env": by_env, "extremes": ratios(groups)}, audits


def run():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bench", type=Path, default=Path("results/bench"))
    p.add_argument("--out", type=Path, default=Path("runs/bench-omit"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    report, rows = study(args.bench)
    finish(args.out, report, rows, args.verify)
    for env, values in report["by_env"].items():
        print(env, values["every"])


if __name__ == "__main__":
    run()
