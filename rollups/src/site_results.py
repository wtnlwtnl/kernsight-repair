"""Audit a two-by-two compiler comparison at #166613, including ordered-list checks."""

from __future__ import annotations

import argparse
import random
from collections import defaultdict
from fractions import Fraction
from itertools import product
from pathlib import Path

from decisions import cost
from factorial_results import field_witness
from indexed_history import GROUPS, LATER, workloads
from indexed_results import FOLDER, LOCK, ORIGINAL
from records import ROOT, check
from score import write
from site_inputs import HERE, LABELS, fixtures, sha, validated
from transfer_results import hex64, read
from transport import command

RECORD = read(HERE / "inputs.json")
ROLES = ("1111", *LABELS)
ALL = (*ROLES, "verify")


def registry(path, series):
    check(
        RECORD["base_tree"] == ORIGINAL["1111"]["compiled"]
        and RECORD["other_inputs"] == sha((ROOT / "repair/indexed/inputs.json").read_bytes()),
        "background",
    )
    check(RECORD["fixture"] == {k: sha(v) for k, v in fixtures().items()}, "fixture generation")
    builds = {}
    for key in ALL:
        b = read((series if key == "1111" else path) / "builds" / (key + ".json"))
        if key != "1111":
            ref = RECORD["builds"][key]
            check(
                sha((HERE / (key + ".patch")).read_bytes()) == ref["patch"]
                and all(b["source"][k] == v for k, v in ref.items())
                and ref["label"] == key
                and ref["counted"] == (key in LABELS),
                "variant",
            )
        else:
            check(b["source"]["tree"] == RECORD["base_tree"], "whole merge")
        check(
            hex64(b["pack"])
            and b["bytes"] > 0
            and set(b["binaries"]) == {"driver", "sysroot", "rustc"}
            and all(map(hex64, b["binaries"].values()))
            and b["source"]["started"] <= b["source"]["ended"],
            "compiler files",
        )
        builds[key] = b
    check(
        len({b["binaries"]["driver"] for b in builds.values()}) == len(ALL)
        and len({b["tools"]["rustc"] for b in builds.values()}) == 1,
        "compiler provenance",
    )
    return builds


def same(x, y):
    return all(x[k] == y[k] for k in ("status", "stderr", "stdout"))


def diagnostics(path, indexed, builds):
    ui = []
    shapes = []
    baseline = indexed / "diagnostics/1111.json"
    ref = read(baseline)
    controls = {}
    check(ref["binaries"] == builds["1111"]["binaries"], "earlier witness identity")
    for role in ALL:
        q = read(path / "diagnostics" / (role + ".json"))
        check(
            q["label"] == role
            and q["binaries"] == builds[role]["binaries"]
            and builds[role]["source"]["ended"] <= q["started"] <= q["ended"],
            "diagnostic compiler",
        )
        if role == "1111":
            check(sha(baseline.read_bytes()) == q["reference"], "earlier checks")
        if role != "verify":
            observed = ref if role == "1111" else q
            items = observed["tests"]
            check(observed["field"]["sha256"] == LOCK["example"]["sha256"], "behavioral witness")
            for row, cfg in zip(items, LOCK["ui"], strict=True):
                check(
                    all(row[k] == v for k, v in cfg.items())
                    and all(hex64(row[k]) for k in ("stdout", "stderr"))
                    and (row["status"] in (0, 1) or row["crash"]),
                    "diagnostic fixture",
                )
            ui.append(
                dict(
                    role=role,
                    n=len(items),
                    preserved=int(field_witness(observed["field"])),
                    failures=sum(x["status"] != 0 for x in items),
                    crashes=sum(x["crash"] for x in items),
                    changed_status=sum(
                        x["status"] != y["status"] for x, y in zip(items, ref["tests"], strict=True)
                    ),
                    changed=sum(not same(x, y) for x, y in zip(items, ref["tests"], strict=True)),
                )
            )
        check(q["shapes"].keys() == RECORD["fixture"].keys(), "shape roster")
        for name, x in sorted(q["shapes"].items()):
            check(
                x["input"] == RECORD["fixture"][name]
                and all(hex64(x[k]) for k in ("stdout", "stderr"))
                and (role == "verify" or not x["records"]),
                "shape inputs",
            )
            base = controls.setdefault(name, x)
            shapes.append(
                dict(
                    role=role,
                    name=name,
                    baseline_status=base["status"],
                    status=x["status"],
                    same=int(same(base, x)),
                    **validated(x["records"]),
                )
            )
    return ui, shapes


def effects(values):
    """Each assignment preserves one baseline throughout the factorial."""
    check(set(values) == set(ROLES), "factorial")

    def evaluate(items):
        base, c, s, both = items
        steps = dict(
            collect=base - c, store=base - s, inline=base - both, interaction=c + s - base - both
        )
        return {k: (v, Fraction(v * 10000, base)) for k, v in steps.items()}

    observed = evaluate([values[k].mid for k in ROLES])
    possible = [evaluate(items) for items in product(*(values[k] for k in ROLES))]
    for name, (delta, rate) in observed.items():
        changes = [r[name][0] for r in possible]
        gaps = [r[name][1] for r in possible]
        yield dict(
            effect=name,
            saved=delta,
            low=min(changes),
            high=max(changes),
            bp=float(rate),
            low_bp=float(min(gaps)),
            high_bp=float(max(gaps)),
            pass20=int(rate >= 20),
            always20=int(min(gaps) >= 20),
            up20=int(rate <= -20),
            always_up20=int(max(gaps) <= -20),
        )


def profiles(path, indexed, builds, series):
    counts = []
    cases = []
    audit = []
    instruments = set()
    signatures = {}
    expected = set()
    for k, task in sorted(workloads().items()):
        common = dict(
            cell=k, benchmark=task["benchmark"], profile=task["profile"], scenario=task["scenario"]
        )
        values = {}
        for label in ALL:
            if label == "1111":
                base = series if task["benchmark"] == "include-blob" else indexed
                target = base / "observations" / f"1111-{k}.json"
            elif label == "verify":
                target = path / "checks" / f"{k}.json"
            else:
                target = path / "observations" / f"{label}-{k}.json"
                expected.add(target.stem)
            q = read(target)
            check(
                q["label"] == label
                and q["cell"] == k
                and q["input"] == LOCK["inputs"][task["benchmark"]]
                and q["binaries"] == builds[label]["binaries"],
                "compiler/input mismatch",
            )
            h = command(dict(q, runs=[]) if label == "verify" else q, task, True)
            check(signatures.setdefault(k, h) == h, "different commands")
            start = builds[label]["source"]["ended"]
            if label == "verify":
                check(
                    q["cargo"] in {x[0] for x in instruments}
                    and start <= q["started"] <= q["ended"]
                    and hex64(q["stdout"])
                    and hex64(q["stderr"]),
                    "checking command",
                )
                audit.append(dict(**common, command=h, status=q["status"], **validated(q["records"])))
                continue
            instruments.add((q["cargo"], q["valgrind"]))
            order = [1, 2, 3]
            random.Random(f"166613:repeats:{label}-{k}").shuffle(order)
            check(
                [x["repeat"] for x in q["runs"]] == order
                and all(start <= x["started"] for x in q["runs"]),
                "repeat order",
            )
            values[label] = cost(q["runs"])
            counts.append(
                dict(**common, role=label, command=h, cpu=q["cpu"][0], **values[label]._asdict())
            )
        cases.extend(dict(**common, **row) for row in effects(values))
    check(
        len(instruments) == 1
        and len(expected) == 39
        and {p.stem for p in (path / "observations").glob("*.json")} == expected,
        "coverage",
    )
    check(
        {p.stem for p in (path / "checks").glob("*.json")} == set(map(str, workloads())),
        "check coverage",
    )
    return counts, cases, audit


def summary(effects, audit):
    groups = defaultdict(list)
    inspections = {r["cell"]: r for r in audit}
    for r in effects:
        groups[r["benchmark"], r["effect"]].append(r)
    for (task, role), g in sorted(groups.items()):
        check(len(g) == GROUPS[task], "configuration group")
        checked = [inspections[x["cell"]] for x in g]
        yield dict(
            benchmark=task,
            effect=role,
            n=len(g),
            minimum_bp=min(r["bp"] for r in g),
            maximum_bp=max(r["bp"] for r in g),
            min_low_bp=min(r["low_bp"] for r in g),
            max_high_bp=max(r["high_bp"] for r in g),
            saves=sum(x["pass20"] for x in g),
            always=sum(x["always20"] for x in g),
            rises=sum(x["up20"] for x in g),
            always_rises=sum(x["always_up20"] for x in g),
            accepted=sum(x["status"] == 0 for x in checked),
            visited=sum(x["snapshots"] > 0 for x in checked),
            min_single=min(x["single"] for x in checked),
            max_single=max(x["single"] for x in checked),
            min_multiple=min(x["multiple"] for x in checked),
            max_multiple=max(x["multiple"] for x in checked),
        )


def report(folder, indexed, series=LATER):
    builds = registry(folder, series)
    ui, shapes = diagnostics(folder, indexed, builds)
    counts, cases, audit = profiles(folder, indexed, builds, series)
    return dict(
        diagnostics=ui,
        fixtures=shapes,
        counts=counts,
        effects=cases,
        checks=audit,
        summary=list(summary(cases, audit)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--measured", type=Path, default=HERE)
    p.add_argument("--indexed", type=Path, default=FOLDER)
    p.add_argument("--output", type=Path, default=HERE / "results")
    p.add_argument("--series", type=Path, default=LATER)
    args = p.parse_args()
    tables = report(args.measured, args.indexed, args.series)
    for name, records in tables.items():
        write(args.output / (name + ".csv"), records)
    for r in tables["summary"]:
        if r["effect"] == "inline":
            print(r)
