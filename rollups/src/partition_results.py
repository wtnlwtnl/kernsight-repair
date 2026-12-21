"""Verify the hashed rustc mono-item lists, co-membership changes and cost contrast."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import re
from collections import Counter
from math import comb
from pathlib import Path
from statistics import median

from metadata_results import BASE as METADATA
from metadata_results import EVENT, check_record, versions
from records import ARCHIVE, ROOT, X86, check, rows
from score import write
from transport import command

BASE = ROOT / "partition"
TASK = dict(benchmark="serde_derive-1.0.219", cell=477, scenario="full", profile="opt")
SOURCE = "9c1eb2462d7ed8ebf4722f07116f06270786095cb7efc5d734d6590dbc549402"
MODES = {"default": [], "one": ["-Ccodegen-units=1"]}
PRINT = "-Zprint-mono-items=yes"
P, A, B, W = "parent", "164484", "163359", str(EVENT)
HEX = re.compile(r"[0-9a-f]{64}")


def read(p):
    return json.loads(gzip.decompress(p.read_bytes()))


def original(label):
    record = json.loads((METADATA / "observations" / (label + ".json")).read_bytes())
    check_record(record, label, versions()[label])
    return record


def phases(label):
    return list(MODES) if label in (P, B) else ["default"]


def schedule():
    items = [(name, i) for name in MODES for i in range(1, 4)]
    random.Random(int(B)).shuffle(items)
    return items


def encoded(s):
    return hashlib.sha256(s.encode()).hexdigest()


def mono(text):
    """Discard source labels and linkage, preserving multiplicity and unit identity."""
    out = []
    for line in text.splitlines():
        name, marker, locations = line.rpartition(" @@")
        check(name.startswith("MONO_ITEM ") and marker, "diagnostic format")
        identifiers = []
        for token in locations.strip().split():
            match = re.fullmatch(r"([^\s]+)\[([A-Za-z]+)\]", token)
            check(match, "unexpected CGU linkage")
            identifiers.append(encoded(match[1]))
        out.append([encoded(name.removeprefix("MONO_ITEM ")), sorted(identifiers)])
    check(out, "no mono-items found")
    return sorted(out)


def eligible(pairs):
    check(pairs and pairs == sorted(pairs), "diagnostic order")
    seen = Counter()
    units = set()
    for item, names in pairs:
        check(
            HEX.fullmatch(item)
            and type(names) is list
            and all(HEX.fullmatch(unit) for unit in names),
            "diagnostic format",
        )
        check(names == sorted(set(names)), "duplicate unit")
        seen[item] += 1
        units.update(names)
    distinct = {name: units for name, units in pairs if seen[name] == 1}
    singles = {k: v[0] for k, v in distinct.items() if len(v) == 1}
    counts = dict(
        lines=len(pairs),
        distinct=len(seen),
        duplicated=len(seen) - len(distinct),
        duplicate_lines=len(pairs) - len(distinct),
        no_unit=sum(not v for v in distinct.values()),
        multiple_units=sum(len(v) > 1 for v in distinct.values()),
        single_unit=len(singles),
        units=len(units),
    )
    return singles, counts


def pair_counts(x, y, allowed=None):
    """Pair counts without assuming CGU identifiers are stable between runs."""
    keys = x.keys() & y.keys()
    if allowed is not None:
        check(set(allowed) <= keys, "not a common item")
        keys = set(allowed)

    def same(items):
        return sum(comb(n, 2) for n in Counter(items).values())

    both = same((x[k], y[k]) for k in keys)
    apart = same(x[k] for k in keys) - both
    together = same(y[k] for k in keys) - both
    pairs = comb(len(keys), 2)
    check(apart + together + both <= pairs, "pair accounting")
    return dict(
        items=len(keys),
        pairs=pairs,
        separated=apart,
        joined=together,
        always_together=both,
        always_apart=pairs - apart - together - both,
        changed_pct=None if not pairs else 100 * (apart + together) / pairs,
    )


def intersection_table(x, y, common):
    """One count per crossing of units on the stated common set of item names."""
    stats = pair_counts(x, y, common)
    grid = Counter((x[k], y[k]) for k in common)

    def counts(assignment):
        size = Counter(assignment[k] for k in common)
        return sorted(size, key=lambda t: (-size[t], t))

    left, right = counts(x), counts(y)
    check(sum(grid.values()) == stats["items"], "item count")
    check(sum(comb(n, 2) for n in grid.values()) == stats["always_together"], "joint rows")
    return [
        dict(parent_unit=i, merged_unit=j, items=grid[u, v])
        for i, u in enumerate(left, 1)
        for j, v in enumerate(right, 1)
    ]


def verify(d, label, done=True):
    ref = original(label)
    check(
        all(
            d[k] == ref[k]
            for k in ("label", "sha", "compiler", "cargo", "archives", "cargo_sha256", "rustc")
        ),
        "compiler mismatch",
    )
    check(d["event"] == EVENT and d["task"] == TASK and d["source"] == SOURCE, "compile target")
    check(d["cargo_args"][2:4] == ["-p", "serde_derive@1.0.219"], "versioned package")
    check(d["valgrind"] == "valgrind-3.24.0", "instrumentation")
    check("-Znext-solver=coherence" in d["argv"] and "opt-level=3" in d["argv"], "options")
    check(
        all("codegen-units" not in flag and "print-mono-items" not in flag for flag in d["argv"]),
        "base arguments",
    )
    check(d["print_flag"] == PRINT and d["options"] == MODES, "switches")
    check(d["finished"] >= d["started"], "measurement time")
    trace = d["traces"]
    check(set(trace) == set(phases(label)), "diagnostics")
    for row in trace.values():
        check(
            row["status"] == 0 and HEX.fullmatch(row["stdout"]) and row["finished"] >= row["started"],
            "diagnostic run",
        )
    seq = schedule() if label in (B, P) else []
    observed = [(run["mode"], run["repeat"]) for run in d["runs"]]
    check((observed == seq if done else observed == seq[: len(observed)]), "repetition order")
    for run in d["runs"]:
        check(type(run["instructions"]) is int and run["instructions"] > 0, "invalid counter")
    return command(d, TASK, True)


def contrast(data):
    rows = []
    limits = {}
    for mode in MODES:
        p, b = (
            [x["instructions"] for x in data[label]["runs"] if x["mode"] == mode] for label in (P, B)
        )
        check(len(p) == len(b) == 3 and min(p + b) > 0, "triples")
        low, mid, high = [
            100 * (right - left) / left
            for left, right in [(max(p), min(b)), (median(p), median(b)), (min(p), max(b))]
        ]
        limits[mode] = (low, mid, high)
        rows.append(
            dict(
                mode=mode,
                parent=median(p),
                changed=median(b),
                low_pct=low,
                median_pct=mid,
                high_pct=high,
                separated=int(min(b) > max(p)),
            )
        )
    lo, md, hi = limits["default"]
    lo_one, mid_one, hi_one = limits["one"]
    result = dict(
        low_pp=lo - hi_one,
        median_pp=md - mid_one,
        high_pp=hi - lo_one,
        positive_default=int(md > 0),
        smaller=int(md > 0 and mid_one < md),
        below_half=int(md > 0 and 2 * abs(mid_one) < md),
        robust_half=int(lo > 0 and 2 * max(abs(hi_one), abs(lo_one)) < lo),
    )
    return rows, result


def score(directory):
    cell = next(r for r in rows(ARCHIVE / "cells.csv") if int(r["cell"]) == TASK["cell"])
    check(
        all(cell[k] == str(v) for k, v in TASK.items())
        and cell["target"] == X86
        and cell["frontend_threads"] == "1"
        and cell["backend"] == "llvm",
        "archived setting",
    )
    records = {label: read(directory / f"{label}.json.gz") for label in versions()}
    args = {verify(d, label) for label, d in records.items()}
    check(len(args) == 1, "compiler arguments changed")
    dimensions = []
    maps = {}
    runs = []
    for label, d in records.items():
        for mode in phases(label):
            maps[label, mode], summ = eligible(d["traces"][mode]["items"])
            check(summ["single_unit"] > 1, "too few shared items")
            dimensions.append(dict(label=label, mode=mode, **summ))
        for position, run in enumerate(d["runs"], 1):
            runs.append(dict(label=label, position=position, **run))
    pairs = []
    common = set.intersection(*(set(v) for v in maps.values()))
    for mode in MODES:
        group = {label for label in records if (label, mode) in maps}
        within = set.intersection(*(set(maps[label, mode]) for label in group))
        if mode == "default":
            grid = intersection_table(maps[P, mode], maps[W, mode], within)
        targets = [(P, b) for b in sorted(group - {P})] + ([(B, W)] if mode == "default" else [])
        for before, after in targets:
            for domain, items in (("pair", None), ("mode", within), ("all", common)):
                pair = pair_counts(maps[before, mode], maps[after, mode], items)
                check(pair["pairs"] > 0, "empty partition comparison")
                pairs.append(dict(mode=mode, before=before, after=after, domain=domain, **pair))
    costs, contrast_row = contrast(records)
    return dict(
        items=dimensions, pairs=pairs, runs=runs, cost=costs, contrast=[contrast_row], grid=grid
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=BASE / "observations")
    p.add_argument("--output", type=Path, default=BASE / "results")
    a = p.parse_args()
    for name, data in score(a.observed).items():
        write(a.output / ("partition_" + name + ".csv"), data)
        print(name, len(data))
