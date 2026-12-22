"""Offline audit of the proposed reexport implementation on Rust #162859."""

from __future__ import annotations

import argparse
import json
import random
from fractions import Fraction
from pathlib import Path

from decisions import GRID, cost
from powerset_results import ALERTS, INPUTS, META, PROTECTED, TREES, check_build, get, read
from quartets import STUDY
from records import check
from reexport_cases import (
    AUX,
    BASE,
    EDITS,
    GRAPH,
    HERE,
    MOD,
    ORIGINAL,
    PRIMARY,
    VERSIONS,
    cases,
    digest,
    document,
)
from score import write
from transfer_results import hex64
from transport import command

LOCK = json.loads((HERE / "inputs.json").read_bytes())


def verify_lock():
    check(STUDY.event == 162859, "select rollup 162859")
    check(LOCK["examples"] == {x.name: x.inputs() for x in cases()}, "validation tasks")
    base = TREES["1111"]
    check(LOCK["original"] == {k: base["changed"][k] for k in (MOD, GRAPH)}, "initial files")
    for label in ("borrow", "tail"):
        check(
            digest((HERE / (label + ".patch")).read_bytes()) == LOCK["patches"][label], "patch bytes"
        )
    for label, rec in LOCK["edits"].items():
        check(label == rec["label"] and rec["base"] == base["compiled"], "wrong basis")
        check(
            hex64(rec["tree"]) and hex64(rec["content"]) and all(map(hex64, rec["files"].values())),
            "hashes",
        )
        check(set(rec["files"]) == ({MOD} if label == "tail" else {MOD, GRAPH}), "different targets")
    check(
        LOCK["edits"]["borrow"]["files"][GRAPH] == LOCK["edits"][PRIMARY]["files"][GRAPH],
        "borrow edit",
    )
    check(len({item["tree"] for item in LOCK["edits"].values()}) == 3, "three implementations")


def check_builds(work, initial):
    builds = {}
    for label in VERSIONS:
        row = get(work / "builds", label)
        src = row["source"]
        check(
            src["started"] <= src["ended"]
            and src["jobs"] == len(set(src["cores"]))
            and hex64(row["pack"])
            and row["bytes"] > 0,
            "build order or archive",
        )
        if label in ORIGINAL:
            check_build(label, row)
            reference = get(initial / "builds", label)
            check(row["binaries"] == reference["binaries"], "rebuilt installations differ")
            check(
                row["witness"]["preserved"] == reference["witness"]["preserved"], "baseline document"
            )
        else:
            check(all(src[k] == v for k, v in LOCK["edits"][label].items()), "source precommitment")
        check(row["tools"] == get(initial / "builds", "1111")["tools"], "compiler settings")
        check(
            set(row["binaries"]) == {"rustc", "rustdoc", "driver", "sysroot"}
            and all(map(hex64, row["binaries"].values())),
            "binary digests",
        )
        builds[label] = row
    check(len({v["binaries"]["driver"] for v in builds.values()}) == len(VERSIONS), "driver identity")
    return builds


def validation(work, builds):
    reports = []
    control = {}
    details = []
    for label in VERSIONS:
        rec = get(work / "probes", label)
        b = builds[label]
        check(rec["label"] == label and rec["binaries"] == b["binaries"], "probe identity")
        check(b["source"]["ended"] <= rec["started"] <= rec["ended"], "trial time")
        w = b["witness"]
        correct = (
            w["entries"] == ["Type"]
            and w["links"] == ["struct.Type.html"]
            and w["summaries"] == ["foo bar baz"]
        )
        check(correct == w["preserved"], "witness indicator")
        docs = agreement = diagnostics = 0
        mismatched = []
        for task, trial in zip(cases(), rec["examples"], strict=True):
            check(trial["name"] == task.name and trial["inputs"] == task.inputs(), "test record")
            outputs = trial["outcomes"]
            check(
                0 < len(outputs) <= len(task.sources)
                and all(r["status"] == 0 for r in outputs[:-1])
                and (len(outputs) == len(task.sources) or outputs[-1]["status"] != 0),
                "subprocess order",
            )
            check(
                all(
                    type(o["status"]) is int and hex64(o["stdout"]) and hex64(o["stderr"])
                    for o in outputs
                ),
                "commands",
            )
            page = trial["document"]
            check(
                (page is not None) == bool(task.summary and outputs[-1]["status"] == 0),
                "document availability",
            )
            if task.summary:
                ok = page is not None and document(task, page)
                projection = (
                    outputs,
                    {k: page[k] for k in ("links", "entries", "summaries")} if page else None,
                )
                docs += ok
            else:
                expected = 0 if task.name.startswith("explicit") else 1
                ok = len(outputs) == len(task.sources) and outputs[-1]["status"] == expected
                projection = outputs, None
                diagnostics += ok
            same = control.setdefault(task.name, projection) == projection
            if not same:
                mismatched.append(task.name)
            agreement += same
            details.append(
                dict(
                    label=label,
                    example=task.name,
                    commands=len(outputs),
                    status=outputs[-1]["status"],
                    expected=int(ok),
                    agrees=int(same),
                    fragments=" | ".join(page["summaries"]) if page else "",
                )
            )
        reports.append(
            dict(
                label=label,
                driver=b["binaries"]["driver"],
                witness=int(correct),
                documents=docs,
                diagnostics=diagnostics,
                agree=agreement,
                different=" ".join(mismatched),
                tested=int(correct and docs == 10 and diagnostics == 4 and not mismatched),
            )
        )
    return reports, details


def shift(x, b):
    return Fraction(10000 * (x - b), b)


def read_profiles(work, initial, builds):
    menu, _, _, _ = read(initial / "builds", initial / "observations")
    prior = menu.values
    p, w = prior["0000"], prior["1111"]
    exceeded = {k for k in ALERTS if shift(w[k].mid, p[k].mid) > 20}
    b_matches = {k for k in ALERTS if META[k]["signs"][1] == "+"}
    check(exceeded == {184, 185, 295} and set(AUX) == exceeded | b_matches, "control menu")
    data = {label: prior[label] for label in ORIGINAL}
    required = set()
    for label in EDITS:
        data[label] = {}
        for k in sorted(META) if label == PRIMARY else AUX:
            r = get(work / "observations", f"{label}-{k}")
            required.add(f"{label}-{k}.json")
            row = META[k]
            ref = get(initial / "observations", f"1111-{k}")
            check(
                r["label"] == label and r["cell"] == k and r["binaries"] == builds[label]["binaries"],
                "cell",
            )
            check(r["input"] == INPUTS[row["benchmark"]], "task")
            check(command(r, row, True) == command(ref, row, True), "compiler arguments")
            check(r["cargo"] == ref["cargo"] and r["valgrind"] == ref["valgrind"], "tool versions")
            order = [1, 2, 3]
            random.Random(f"162859:repeats:{label}-{k}").shuffle(order)
            check([x["repeat"] for x in r["runs"]] == order, "repetition order")
            check(all(x["started"] >= builds[label]["source"]["ended"] for x in r["runs"]), "timing")
            data[label][k] = cost(r["runs"])
    check({p.name for p in (work / "observations").glob("*.json")} == required, "profile coverage")
    return data, p, w


def decisions(data, p, w, tests):
    behavior = {r["label"]: r["tested"] for r in tests}
    cells = []
    report = []
    for label, counts in data.items():
        for k, c in sorted(counts.items()):
            meta = META[k]
            ref = w[k] if k in PROTECTED else p[k]
            cells.append(
                dict(
                    label=label,
                    cell=k,
                    benchmark=meta["benchmark"],
                    profile=meta["profile"],
                    scenario=meta["scenario"],
                    group=meta["group"],
                    reference="W" if k in PROTECTED else "P",
                    local_failure=int(k in ALERTS and shift(w[k].mid, p[k].mid) > 20),
                    b_match=int(k in ALERTS and meta["signs"][1] == "+"),
                    **c._asdict(),
                    vs_w_bp=float(shift(c.mid, w[k].mid)),
                    vs_p_bp=float(shift(c.mid, p[k].mid)),
                    upper_bp=float(shift(c.high, ref.low)),
                )
            )
        for scope, menu in (
            ("control", AUX),
            ("alerts", ALERTS),
            ("protected", [*ALERTS, *PROTECTED]),
        ):
            if set(menu) - counts.keys():
                continue
            for name, cap in GRID.items():
                for robust in (False, True):
                    margins = {}
                    for k in menu:
                        b = w[k] if k in PROTECTED else p[k]
                        margins[k] = (
                            shift(counts[k].high, b.low) if robust else shift(counts[k].mid, b.mid)
                        )
                    fail = sorted(k for k, v in margins.items() if v > cap)
                    limit = max(margins.values())
                    report.append(
                        dict(
                            label=label,
                            scope=scope,
                            tolerance=name,
                            mode="range" if robust else "median",
                            keys=len(menu),
                            passed=len(menu) - len(fail),
                            failed=" ".join(map(str, fail)),
                            required_bp=float(max(0, limit)),
                            worst=min(k for k, v in margins.items() if v == limit),
                            behavior=behavior[label],
                            both=int(not fail and behavior[label]),
                        )
                    )
    return cells, report


def tables(work, initial):
    verify_lock()
    builds = check_builds(work, initial)
    tests, checks = validation(work, builds)
    data, p, w = read_profiles(work, initial, builds)
    cells, summary = decisions(data, p, w, tests)
    return dict(validation=tests, examples=checks, cells=cells, decisions=summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measured", type=Path, default=HERE)
    parser.add_argument("--initial", type=Path, default=BASE)
    parser.add_argument("--output", type=Path, default=HERE / "results")
    a = parser.parse_args()
    result = tables(a.measured, a.initial)
    for k, recs in result.items():
        write(a.output / (k + ".csv"), recs)
    for r in result["decisions"]:
        if r["mode"] == "median" and r["tolerance"] == "0.2%":
            print(r["label"], r["scope"], r["passed"], r["required_bp"], r["behavior"])
