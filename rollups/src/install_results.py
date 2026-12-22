"""Repeated installations of the same compilers, with order-balanced native timing."""

from __future__ import annotations

import argparse
from itertools import permutations
from pathlib import Path
from statistics import median, quantiles

from native_results import (
    HOME,
    INPUTS,
    SECOND_NAMES,
    SECOND_PAIRS,
    differences,
    elapsed,
    load,
    ranked,
    specification,
    valid,
)
from records import ROOT, check
from score import write

SEED = "165760-native-03"
ORDERS = tuple("".join(p) for p in permutations(SECOND_NAMES))
INSTALL = tuple(ranked(ORDERS, "install", SEED))
# The 24 permutations split into six sets of four cyclic rotations.
BASE_ORDERS = tuple(order for order in ORDERS if order[0] == "w")
HERE = HOME / "installs"


def schedule(index, block, *, warmup=False):
    check(0 <= index < 24 and 0 <= block < (2 if warmup else 4), "index or block out of range")
    tag = f"{index}/{'warm' if warmup else 'main'}"
    tasks = ranked(INPUTS, f"tasks/{tag}/{block}", SEED)
    result = []
    for task in tasks:
        if warmup:
            order = ranked(ORDERS, f"warm/{index}/{task}", SEED)[block]
        else:
            group, item = divmod(index, 6)
            base = ranked(BASE_ORDERS, f"base/{group}/{task}", SEED)[item]
            i = ranked(range(4), f"offset/{index}/{task}", SEED)[block]
            order = base[i:] + base[:i]
        result.extend((task, role) for role in order)
    return result


def design(original, builds, fusion):
    return specification(load(original / "whole.json"), builds, fusion) | dict(
        seed=SEED, groups=24, size=4
    )


def verify_set(record, index, spec):
    check(record["install"] == index and record["order"] == INSTALL[index], "installation order")
    for phase, n in (("warmup", 2), ("blocks", 4)):
        blocks = record[phase]
        check(len(blocks) == n, "incomplete set")
        for i, block in enumerate(blocks):
            rows = block["runs"]
            check(
                block["number"] == i
                and [(r["task"], r["role"]) for r in rows]
                == schedule(index, i, warmup=phase == "warmup"),
                "invocation order",
            )
            check(
                record["started"] <= block["started"] <= block["ended"] <= record["ended"],
                "block time",
            )
            for r in rows:
                check(type(r["status"]) is int and type(r["output"]) is bool, "bad status")
                check(
                    all(
                        type(r[k]) is int and r[k] >= 0
                        for k in ("elapsed_ns", "user_us", "system_us")
                    )
                    and r["elapsed_ns"] > 0
                    and r["user_us"] + r["system_us"] > 0,
                    "bad timing",
                )
                check(valid(r) == (r["failure"] is None), "failure visibility")
    expected = {role: spec["builds"][version]["binaries"] for role, version in SECOND_NAMES.items()}
    check(record["binaries"] == expected, "installed binaries changed")


def verify(data, spec, complete=True):
    check(data["spec"] == spec and len(data["cpu"]) == 1, "experiment identity")
    sets = data["sets"]
    check(len(sets) <= 24 and (not complete or len(sets) == 24), "installation count")
    check(
        all(r["load"] == "no-other-study-job" for r in data["sessions"]), "other concurrent workload"
    )
    starts = [r["initial_install"] for r in data["sessions"]]
    check(
        starts and starts[0] == 0 and starts == sorted(starts) and starts[-1] <= len(sets),
        "restart sequence",
    )
    for i, record in enumerate(sets):
        check(record["session"] == max(j for j, s in enumerate(starts) if s <= i), "session")
        if i:
            check(sets[i - 1]["ended"] <= record["started"], "overlapping installations")
        verify_set(record, i, spec)


def combine(items, n):
    values = [v["median_pct"] for v in items if v["pairs"] == 4]
    q = quantiles(values, method="inclusive") if len(values) >= 2 else [""] * 3
    return dict(
        expected=n,
        complete=len(values),
        faster=sum(x < 0 for x in values),
        slower=sum(x > 0 for x in values),
        q25=q[0],
        median_pct=median(values) if values else "",
        q75=q[2],
        minimum=min(values, default=""),
        maximum=max(values, default=""),
    )


def analyze(data):
    paired = []
    summary = []
    failures = []
    for index, record in enumerate(data["sets"]):
        for phase in ("warmup", "blocks"):
            for block in record[phase]:
                for row in block["runs"]:
                    if not valid(row):
                        failures.append(
                            dict(install=index, phase=phase, block=block["number"], **row)
                        )
        series = []
        for block in record["blocks"]:
            series.append({(r["task"], r["role"]): r for r in block["runs"]})
        order = record["order"]
        for task in INPUTS:
            for metric in ("elapsed", "cpu"):
                for contrast in SECOND_PAIRS:
                    a, b = contrast
                    delta = differences(
                        [
                            (elapsed(row[task, a], metric), elapsed(row[task, b], metric))
                            for row in series
                        ]
                    )
                    paired.append(
                        dict(
                            install=index,
                            order=order,
                            task=task,
                            metric=metric,
                            contrast=contrast,
                            before=int(order.index(a) < order.index(b)),
                            **delta,
                        )
                    )
    for task in INPUTS:
        for metric in ("elapsed", "cpu"):
            for contrast in SECOND_PAIRS:
                rows = [
                    r
                    for r in paired
                    if (r["task"], r["metric"], r["contrast"]) == (task, metric, contrast)
                ]
                for part in ("all", "before", "after") if contrast == "xw" else ("all",):
                    subset = [
                        r for r in rows if part == "all" or r["before"] == int(part == "before")
                    ]
                    n = 24 if part == "all" else 12
                    check(len(subset) == n, "balance")
                    summary.append(
                        dict(
                            task=task,
                            metric=metric,
                            contrast=contrast,
                            subset=part,
                            **combine(subset, n),
                        )
                    )
    info = dict(
        sessions=len(data["sessions"]),
        installations=len(data["sets"]),
        warmup=sum(len(b["runs"]) for x in data["sets"] for b in x["warmup"]),
        timed=sum(len(b["runs"]) for x in data["sets"] for b in x["blocks"]),
        failures=len(failures),
    )
    return dict(installs=paired, summary=summary, counts=[info])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=HERE / "observations.json.gz")
    p.add_argument("--original", type=Path, default=ROOT / "repair/observations")
    p.add_argument("--builds", type=Path, default=ROOT / "repair/transfer/builds")
    p.add_argument("--fusion-builds", type=Path, default=ROOT / "repair/fusion/builds")
    p.add_argument("--output", type=Path, default=HERE / "results")
    a = p.parse_args()
    data = load(a.observed)
    verify(data, design(a.original, a.builds, a.fusion_builds))
    results = analyze(data)
    for name, rows in results.items():
        write(a.output / (name + ".csv"), rows)
    print(results["counts"][0])
