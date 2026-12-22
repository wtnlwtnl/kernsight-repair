"""Verify the cross-implementation comparison on the parent of Rust #166613."""

from __future__ import annotations

import argparse
import hashlib
import random
from collections import defaultdict
from pathlib import Path

from decisions import GRID, cost
from factorial_results import field_witness
from indexed_history import BACKGROUNDS, GROUPS, HERE, LATER, SPLITS, workloads
from records import ROOT, check
from score import write
from transfer_results import hex64, increase, read
from transport import command

LOCK = read(HERE / "inputs.json")
ORIGINAL = read(LATER / "trees.json")["variants"]
ALL = tuple(label for triplet in BACKGROUNDS.values() for label in triplet)
FOLDER = HERE / "extension"
TARGET = "compiler/rustc_passes/src/dead.rs"


def verify_lock():
    patch = (ROOT / "repair/liveness/split.patch").read_bytes()
    port = patch.replace(
        b" use rustc_hir::def_id::{DefId, LocalDefId,",
        b" use rustc_hir::def_id::{DefId, DefIdSet, LocalDefId,",
    )
    check(
        hashlib.sha256(patch).hexdigest() == LOCK["patch"]
        and hashlib.sha256(port).hexdigest() == LOCK["port"],
        "wrong patch",
    )
    check(
        LOCK["later_suite"] == read(LATER / "resources.json")["suite.tgz"]["sha256"]
        and LOCK["earlier_suite"] == read(ROOT / "repair/manifest.json")["suite_sha256"],
        "benchmark suites",
    )
    check(set(LOCK["inputs"]) == set(GROUPS), "benchmark roster")
    for name, h in LOCK["inputs"].items():
        path = LATER if name == "include-blob" else ROOT / "repair/transfer"
        check(h == read(path / "inputs.json")[name], "input lock")
    check(
        len(LOCK["ui"]) == 244
        and len({r["name"] for r in LOCK["ui"]}) == 244
        and LOCK["example"] in LOCK["ui"],
        "UI roster",
    )
    for name, bits in SPLITS.items():
        rec = LOCK["builds"][name]
        check(
            rec["label"] == name
            and rec["before"] == bits
            and rec["previous"] == ORIGINAL[bits]["compiled"]
            and rec["original"] == ORIGINAL[bits]["changed"][TARGET],
            "base revision",
        )
    check(
        LOCK["builds"]["split-p"]["edited"] == LOCK["builds"]["split-w"]["edited"], "different ports"
    )


def verify_builds(series, directory):
    data = {}
    for key in ALL:
        path = directory if key in SPLITS else series
        row = read(path / "builds" / (key + ".json"))
        s = row["source"]
        if key in SPLITS:
            check(all(s[k] == v for k, v in LOCK["builds"][key].items()), "incorrect adaptation")
        else:
            check(
                s["label"] == key
                and s["tree"] == ORIGINAL[key]["compiled"]
                and s["content"] == ORIGINAL[key]["content"],
                "wrong original",
            )
        check(hex64(row["pack"]) and row["bytes"] > 0 and s["started"] <= s["ended"], "build data")
        check(
            set(row["binaries"]) == {"rustc", "driver", "sysroot"}
            and all(map(hex64, row["binaries"].values())),
            "binary identifiers",
        )
        data[key] = row
    check(len({r["tools"]["rustc"] for r in data.values()}) == 1, "different compiler tags")
    check(len({r["binaries"]["driver"] for r in data.values()}) == len(ALL), "same driver")
    return data


def ui_summary(directory, builds):
    observations = {}
    for label in ALL:
        data = read(directory / "diagnostics" / (label + ".json"))
        check(
            data["label"] == label
            and data["binaries"] == builds[label]["binaries"]
            and builds[label]["source"]["ended"] <= data["started"] <= data["ended"],
            "diagnostic build",
        )
        example = data["field"]
        check(
            example["file"] == LOCK["example"]["name"]
            and example["sha256"] == LOCK["example"]["sha256"]
            and example["status"] in (0, 1),
            "witness",
        )
        for row, test in zip(data["tests"], LOCK["ui"], strict=True):
            check(all(row[k] == v for k, v in test.items()), "diagnostic input")
            check(
                (row["status"] in (0, 1) or row["crash"])
                and hex64(row["stdout"])
                and hex64(row["stderr"]),
                "diagnostic result",
            )
        observations[label] = data
    for bg, labels in BACKGROUNDS.items():
        for label in labels:
            data = observations[label]
            for ref in labels[:2]:
                pairs = list(zip(data["tests"], observations[ref]["tests"], strict=True))
                yield dict(
                    context=bg,
                    label=label,
                    reference=ref,
                    field=int(field_witness(data["field"])),
                    tests=len(pairs),
                    crashes=sum(x["crash"] for x, _ in pairs),
                    accepted=sum(x["status"] == 0 for x, _ in pairs),
                    changed_status=sum(x["status"] != y["status"] for x, y in pairs),
                    changed=sum(
                        any(x[k] != y[k] for k in ("status", "stdout", "stderr")) for x, y in pairs
                    ),
                )


def readings(series, directory, builds):
    values = defaultdict(dict)
    records = []
    names = set()
    commands = {}
    tools = set()
    for cell, item in sorted(workloads().items()):
        for label in ALL:
            new = label in SPLITS or item["benchmark"] != "include-blob"
            tag = f"{label}-{cell}"
            if new:
                names.add(tag)
            raw = read((directory if new else series) / "observations" / (tag + ".json"))
            check(
                raw["label"] == label
                and raw["cell"] == cell
                and raw["binaries"] == builds[label]["binaries"]
                and raw["input"] == LOCK["inputs"][item["benchmark"]],
                "wrong tool or input",
            )
            sig = command(raw, item, True)
            check(commands.setdefault(cell, sig) == sig, "command changed")
            order = [1, 2, 3]
            random.Random("166613:repeats:" + tag).shuffle(order)
            check(order == [r["repeat"] for r in raw["runs"]], "run order")
            check(
                all(builds[label]["source"]["ended"] <= x["started"] for x in raw["runs"]),
                "profile before build",
            )
            tools.add((raw["cargo"], raw["valgrind"]))
            c = cost(raw["runs"])
            values[cell][label] = c
            records.append(
                dict(
                    cell=cell,
                    label=label,
                    benchmark=item["benchmark"],
                    new=int(new),
                    cpu=raw["cpu"][0],
                    command=sig,
                    **c._asdict(),
                )
            )
    check(
        len(names) == 62 and {p.stem for p in (directory / "observations").glob("*.json")} == names,
        "pairing coverage",
    )
    check(len(tools) == 1 and len(records) == 78, "tool versions")
    return values, records


def direction(x, y, bp, range_only):
    """-1 means reduced, 1 raised and 0 neither supported. Compare to the original y."""
    lo, hi = (0, 2) if range_only else (1, 1)
    saved = y[lo] - x[hi]
    added = x[lo] - y[hi]
    if saved > 0 and 10000 * saved >= bp * y[lo]:
        return -1
    if added > 0 and 10000 * added >= bp * y[hi]:
        return 1
    return 0


def compare(values):
    for cell, item in sorted(workloads().items()):
        for ctx, (base, official, split) in BACKGROUNDS.items():
            for x, y, tag in (
                (official, base, "index"),
                (split, base, "split"),
                (split, official, "difference"),
            ):
                a, b = values[cell][x], values[cell][y]
                for bp in (0, *GRID.values()):
                    for mode in ("median", "range"):
                        yield dict(
                            context=ctx,
                            cell=cell,
                            benchmark=item["benchmark"],
                            profile=item["profile"],
                            scenario=item["scenario"],
                            effect=tag,
                            numerator=x,
                            denominator=y,
                            middle_bp=increase(a.mid, b.mid),
                            low_bp=increase(a.low, b.high),
                            high_bp=increase(a.high, b.low),
                            threshold_bp=bp,
                            mode=mode,
                            direction=direction(a, b, bp, mode == "range"),
                        )


def totals(data):
    by = defaultdict(list)
    for r in data:
        k = tuple(r[n] for n in ("context", "benchmark", "effect", "threshold_bp", "mode"))
        by[k].append(r)
    for (ctx, name, contrast, bp, mode), group in sorted(by.items()):
        check(len(group) == GROUPS[name], "family coverage")
        yield dict(
            context=ctx,
            benchmark=name,
            effect=contrast,
            threshold_bp=bp,
            mode=mode,
            n=len(group),
            reduced=sum(x["direction"] < 0 for x in group),
            increased=sum(x["direction"] > 0 for x in group),
            least_median_bp=min(x["middle_bp"] for x in group),
            most_median_bp=max(x["middle_bp"] for x in group),
        )


def span(data):
    """Report the envelope across backgrounds without pooling counts or duplicating cells."""
    groups = defaultdict(list)
    for r in data:
        if r["threshold_bp"] == 20 and r["mode"] == "range":
            groups[r["benchmark"], r["effect"]].append(r)
    for (benchmark, effect), g in sorted(groups.items()):
        n = GROUPS[benchmark]
        check(len(g) == len({(r["cell"], r["context"]) for r in g}) == n * len(BACKGROUNDS), "pairs")
        yield dict(
            benchmark=benchmark,
            effect=effect,
            configurations=n,
            contrasts=len(g),
            median_min_bp=min(r["middle_bp"] for r in g),
            median_max_bp=max(r["middle_bp"] for r in g),
            lowest_bp=min(r["low_bp"] for r in g),
            highest_bp=max(r["high_bp"] for r in g),
            lower_all=sum(r["high_bp"] < 0 for r in g),
            higher_all=sum(r["low_bp"] > 0 for r in g),
            reduced=sum(r["direction"] < 0 for r in g),
            increased=sum(r["direction"] > 0 for r in g),
        )


def report(series, directory):
    verify_lock()
    builds = verify_builds(series, directory)
    inputs, counts = readings(series, directory, builds)
    diffs = list(compare(inputs))
    return dict(
        scan_counts=counts,
        scan_changes=diffs,
        scan_summary=list(totals(diffs)),
        scan_span=list(span(diffs)),
        scan_tests=list(ui_summary(directory, builds)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original", type=Path, default=LATER)
    p.add_argument("--measurements", type=Path, default=FOLDER)
    p.add_argument("--output", type=Path, default=FOLDER / "results")
    args = p.parse_args()
    d = report(args.original, args.measurements)
    for key, table in d.items():
        write(args.output / (key + ".csv"), table)
    for r in d["scan_summary"]:
        if r["threshold_bp"] == 20 and r["mode"] == "median" and r["effect"] == "difference":
            print(r)
