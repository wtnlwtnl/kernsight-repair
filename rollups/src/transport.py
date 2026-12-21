"""Recheck the selected Rust CI binaries, commands and nested out-of-environment contrasts."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import defaultdict
from pathlib import Path
from statistics import median

from decisions import Cost, cost
from records import ROOT, X86, check, rows
from score import write

HERE = ROOT / "replication"
CONTROLS = {
    "RUSTC_FORCE_INCR_COMP_ARTIFACT_HEADER": "rustc-perf",
    "RUSTC_FORCE_RUSTC_VERSION": "rustc-perf",
}
CONTRASTS = ("ba", "bp", "wp")
MARGINS = (0, 10, 20, 50)
ROLES = "pwab"


def command(record, item, controlled):
    """Shared checks for both exercises that use the Cargo capture shim."""
    profile = item["profile"]
    tool = "rustdoc" if profile.startswith("doc") else "rustc"
    args = record["argv"]
    cargo = record["cargo_args"]
    check(record["tool"] == cargo[0] == tool and "--locked" in cargo, "leaf program")
    check(record.get("controls", {}) == (CONTROLS if controlled else {}), "wrong environment setting")
    check(
        [arg for arg in args if arg.startswith("-Zthreads=")]
        == ["-Zthreads=" + str(item.get("local_workers", 1))]
        and "-Zincremental-verify-ich" in args
        and "--record-ks-invocation" not in args,
        "wrapper flags",
    )
    check(
        (profile == "opt") == ("--release" in cargo)
        and (profile == "check") == ("check" in cargo)
        and (profile == "doc-json") == ("--output-format=json" in args),
        "profile",
    )
    scenario = item["scenario"]
    incr = scenario.startswith("incr-")
    check(incr == any(x.startswith("incremental=") for x in args), "incremental switch")
    for x in record["runs"]:
        check(
            x["started"] <= x["prepared"] <= x["finished"]
            and x["patched"] == scenario.startswith("incr-patched")
            and x["warm"] == (incr and scenario != "incr-full"),
            "incremental setup",
        )
    check(len(record["cpu"]) == 1, "not pinned")
    return hashlib.sha256(json.dumps([tool, cargo, args], separators=(",", ":")).encode()).hexdigest()


def verified(record, item, role, position, inputs, controlled):
    k = item["sha_" + role]
    check(
        record["event"] == int(item["event"])
        and record["cell"] == int(item["cell"])
        and record["role"] == role
        and record["position"] == position
        and record["sha"] == k,
        "task",
    )
    check(
        record["input"] == item["benchmark"] and record["source"] == inputs[item["benchmark"]],
        "input",
    )
    check(
        "commit-hash: " + k in record["compiler"] and "host: " + X86 in record["compiler"], "compiler"
    )
    check(set(record["archives"]) == {"rustc", "rust-std"}, "incomplete archive")
    for part, entry in record["archives"].items():
        check(
            entry["url"]
            == f"https://ci-artifacts.rust-lang.org/rustc-builds/{k}/{part}-nightly-{X86}.tar.xz"
            and re.fullmatch("[0-9a-f]{64}", entry["sha256"])
            and entry["bytes"] > 0,
            "CI manifest",
        )
    cmd = command(record, item, controlled)
    return cost(record["runs"]), cmd


def order(event):
    roles = list(ROLES)
    random.Random(f"165151-{event}").shuffle(roles)
    return roles


def acquire(cases, observed, controlled, *, extended=False):
    roles = ROLES + ("c" if extended else "")
    inputs = json.loads((HERE / "inputs.json").read_bytes())
    by_task = defaultdict(dict)
    audit = []
    tools = set()
    archives = {}
    argv = {}
    for item in cases:
        event = int(item["event"])
        by_task[event]["archive"] = {role: Cost(*([int(item[role])] * 3)) for role in roles}
        for name, folder in (("original", observed), ("controlled", controlled)):
            costs = {}
            sequence = order(event) + (["c"] if extended else [])
            for pos, role in enumerate(sequence, 1):
                file = folder / f"{event}-{role}.json"
                if not file.is_file():
                    continue
                rec = json.loads(file.read_bytes())
                point, h = verified(rec, item, role, pos, inputs, name == "controlled")
                check(
                    archives.setdefault(rec["sha"], rec["archives"]) == rec["archives"],
                    "binary mismatch",
                )
                check(argv.setdefault(event, h) == h, "arguments changed within event " + str(event))
                tools.add((rec["cargo"], rec["valgrind"]))
                costs[role] = point
                audit.append(
                    dict(
                        event=event,
                        cell=item["cell"],
                        condition=name,
                        position=pos,
                        role=role,
                        sha=rec["sha"],
                        cpu=rec["cpu"][0],
                        command=h,
                        **point._asdict(),
                        spread_bp=10000 * (point.high - point.low) / point.mid,
                    )
                )
            if len(costs) == len(roles):
                by_task[event][name] = costs
    check(len(tools) <= 1, "different instrumentation")
    return by_task, audit


def comparisons(values, bp=0, conservative=False, *, extra=()):
    """Strict at zero, otherwise inclusive relative to the right operand."""
    flags = {}
    shifts = {}
    for pair in (*CONTRASTS, *extra):
        x, y = pair
        a = values[x].low if conservative else values[x].mid
        b = values[y].high if conservative else values[y].mid
        flags[pair] = int(a > b and (a - b) * 10000 >= bp * b)
        shifts[pair + "_bp"] = 10000 * (a - b) / b
    flags["two"] = flags["ba"] * flags["bp"]
    flags["three"] = flags["two"] * flags["wp"]
    return flags | shifts


def classify(cases, by_task):
    for row in cases:
        event = int(row["event"])
        for name, values in by_task[event].items():
            for mode in ("median",) if name == "archive" else ("median", "range"):
                for margin in MARGINS:
                    r = comparisons(values, margin, mode == "range")
                    yield dict(
                        event=event,
                        cell=row["cell"],
                        benchmark=row["benchmark"],
                        profile=row["profile"],
                        scenario=row["scenario"],
                        chosen=row["best"],
                        extra=row["other"],
                        condition=name,
                        statistic=mode,
                        margin_bp=margin,
                        **{c: values[c].mid for c in ROLES},
                        **r,
                    )


def groups(cases):
    return {
        "all": {int(x["event"]) for x in cases},
        "without_examples": {int(x["event"]) for x in cases if not int(x["motivated"])},
        "budget": {int(x["event"]) for x in cases if int(x["budget"])},
        "full": {int(x["event"]) for x in cases if x["scenario"] == "full"},
        "incremental": {int(x["event"]) for x in cases if x["scenario"] != "full"},
    }


def summary(cases, events):
    counts, agreements = [], []
    by = defaultdict(dict)
    for r in events:
        by[r["condition"], r["statistic"], r["margin_bp"]][r["event"]] = r
    for scope, subset in groups(cases).items():
        for (condition, statistic, bp), data in by.items():
            keys = sorted(subset & set(data))
            tests = (*CONTRASTS, "two", "three")
            row = dict(
                scope=scope,
                condition=condition,
                statistic=statistic,
                margin_bp=bp,
                eligible=len(subset),
                n=len(keys),
                missing=" ".join(map(str, sorted(subset - set(keys)))),
            )
            row.update({k: sum(data[i][k] for i in keys) for k in tests})
            row.update(
                {
                    "median_" + k + "_bp": median(data[i][k + "_bp"] for i in keys) if keys else None
                    for k in CONTRASTS
                }
            )
            counts.append(row)
            if condition != "original":
                continue
            other = by.get(("controlled", statistic, bp), {})
            pair = set(keys) & set(other)
            for k in tests:
                sizes = {
                    f"p{x}{y}": sum(data[i][k] == x and other[i][k] == y for i in pair)
                    for x in (0, 1)
                    for y in (0, 1)
                }
                check(sum(sizes.values()) == len(pair), "incomplete settings")
                agreements.append(
                    dict(scope=scope, statistic=statistic, margin_bp=bp, test=k, n=len(pair), **sizes)
                )
    return counts, agreements


def benchmark_sensitivity(cases, outcomes, paired=False):
    """One row per observed event, grouped by benchmark. Preserve pairings."""
    names = {int(x["event"]): x["benchmark"] for x in cases}
    check(len(names) == len(cases), "duplicate event")
    groups = defaultdict(dict)
    for r in outcomes:
        data = groups[r["condition"], r["statistic"], r["margin_bp"]]
        i = int(r["event"])
        check(i in names and i not in data, "unpaired or duplicated observation")
        data[i] = r
    for (condition, statistic, margin), observed in groups.items():
        for metric in ("three", "c_three", "difference", "b_strict") if paired else ("three",):
            buckets = defaultdict(list)
            for i, r in observed.items():
                b = r["three"]
                c = r["c_three"] if paired else 0
                check(b in (0, 1) and c in (0, 1), "non-binary indicator")
                buckets[names[i]].append(b - c if metric == "difference" else r[metric])
            n = len(observed)
            total = sum(map(sum, buckets.values()))
            other = {
                key: (total - sum(group)) / (n - len(group))
                for key, group in buckets.items()
                if len(group) < n
            }
            base = dict(
                condition=condition,
                statistic=statistic,
                margin_bp=margin,
                outcome=metric,
                eligible=len(names),
                n=n,
                names=len(buckets),
                total=total,
                by_event=total / n,
                by_name=sum(sum(v) / len(v) for v in buckets.values()) / len(buckets),
                min_without=min(other.values(), default=""),
                max_without=max(other.values(), default=""),
            )
            for name, group in sorted(buckets.items()):
                yield dict(
                    **base,
                    benchmark=name,
                    events=len(group),
                    numerator=sum(group),
                    excluding=other.get(name, ""),
                )


def analyze(cases, observed, controlled, require_all=True):
    task, audit = acquire(cases, observed, controlled)
    missing = [
        (k, name)
        for k, data in task.items()
        for name in ("original", "controlled")
        if name not in data
    ]
    if require_all:
        check(not missing, f"missing task results {missing}")
    outcomes = list(classify(cases, task))
    totals, pairs = summary(cases, outcomes)
    return dict(
        tasks=audit,
        comparisons=outcomes,
        summary=totals,
        agreement=pairs,
        workload_sensitivity=list(benchmark_sensitivity(cases, outcomes)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=HERE / "observations")
    p.add_argument("--controlled", type=Path, default=HERE / "controlled")
    p.add_argument("--output", type=Path, default=HERE / "results")
    p.add_argument("--partial", action="store_true", help="list incomplete events, keep denominators")
    args = p.parse_args()
    cases = list(rows(HERE / "cases.csv"))
    results = analyze(cases, args.observed, args.controlled, not args.partial)
    for label, group in results.items():
        if group:
            write(args.output / (label + ".csv"), group)
    for r in results["summary"]:
        if r["scope"] == "all" and r["margin_bp"] == 0:
            print(
                r["condition"],
                r["statistic"],
                r["n"],
                "of",
                r["eligible"],
                "nested",
                r["ba"],
                r["two"],
                r["three"],
            )
