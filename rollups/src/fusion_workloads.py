"""Align an untimed audit of ordered exports and linker entries with actual compiler work."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from fusion_cases import FIELDS
from fusion_results import HERE, counter_check, matrix
from fusion_transfer import OUTCOMES, cells, collect
from records import check
from score import write
from transfer_inputs import BASE, CARGO, LLVM, extension, selected
from transfer_results import hex64, read
from transport import command


def classify(row):
    """Only successful invocations with a positive number of calls exercise the assertions."""
    empty = dict(calls="", lists="", **dict.fromkeys(FIELDS, ""))
    if row["phase"] == "incomplete":
        check(row["failure"] and "status" not in row, "preparation or invocation failure")
        return dict(kind="incomplete", status="", **empty)
    check(row["phase"] == "final" and type(row["status"]) is int and hex64(row["stderr"]), "process")
    if row["status"]:
        return dict(kind="failed", status=row["status"], **empty)
    records = row["records"]
    for event in records:
        check(set(event) == {"crate", "lto", *FIELDS}, "counters")
        counter_check(event)
    totals = {k: sum(log[k] for log in records) for k in FIELDS}
    kind = "reuse" if totals["shared"] > 0 else "no_reuse" if records else "not_called"
    return dict(kind=kind, status=0, calls=len(records), lists=2 * len(records), **totals)


def checked(untimed, profiles, counts):
    tasks = selected() | extension()
    inputs = read(BASE / "inputs.json")
    checker = read(profiles / "checked.json")
    matrix(checker)
    check(
        {p.name for p in untimed.glob("*.json")} == {f"{c}.json" for c in tasks},
        "incomplete or extra workload reports",
    )
    commands = {r["cell"]: r["command"] for r in counts if r["label"] == "fuse"}
    check(commands.keys() == tasks.keys(), "profile commands")
    packs = set()
    result = {}
    for cell, task in sorted(tasks.items()):
        r = read(untimed / f"{cell}.json")
        check(r["cell"] == cell and r["source"] == inputs[task["benchmark"]], "workload identity")
        check(
            r["binaries"] == checker["binaries"]
            and r["cargo"] == CARGO
            and r["llvm"] == LLVM
            and len(r["cpu"]) == 1
            and hex64(r["pack"])
            and checker["ended"] <= r["sealed"],
            "installation",
        )
        packs.add((r["pack"], r["sealed"]))
        q = classify(r)
        if r["phase"] == "final":
            check(r["sealed"] <= r["started"] <= r["finished"], "clock")
            check("runs" not in r and "instructions" not in r, "unexpected timing record")
            check(
                command(dict(r, runs=[]), task, True) == commands[cell],
                "different compiler arguments",
            )
        result[cell] = dict(**q, command=commands[cell] if r["phase"] == "final" else "")
    check(len(packs) == 1, "installation changed")
    return result


def by_state(rows):
    groups = defaultdict(list)
    for x in rows:
        for state in ("all", x["kind"]):
            groups[x["panel"], state, x["mode"], x["cap_bp"]].append(x)
    for (panel, state, mode, cap), g in sorted(groups.items()):
        good = [r for r in g if r["status"] == 0]
        yield dict(
            panel=panel,
            kind=state,
            mode=mode,
            cap_bp=cap,
            n=len(g),
            names=len({x["benchmark"] for x in g}),
            link_bin=sum(x["link_bin"] for x in g),
            completed=len(good),
            tested=sum(r["calls"] > 0 for r in good),
            lists=sum(r["lists"] for r in good),
            reused=sum(r["shared"] > 0 for r in good),
            **{k: sum(x[k] for x in g) for k in OUTCOMES},
        )


def tables(untimed, observed, builds, profiles, **archives):
    data, counts, links = collect(observed, builds, profiles, **archives)
    audit = checked(untimed, profiles, counts)
    rows = [dict(**r, **audit[r["cell"]]) for r in cells(data, links)]
    return dict(
        walk_cells=[r for r in rows if r["mode"] == "median" and r["cap_bp"] == 20],
        walk_strata=list(by_state(rows)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("untimed", "observations", "builds", "profiles"):
        p.add_argument("--" + k, type=Path, default=HERE / k)
    p.add_argument("--initial-observations", type=Path, default=BASE / "observations")
    p.add_argument("--initial-builds", type=Path, default=BASE / "builds")
    p.add_argument("--output", type=Path, default=HERE / "results")
    a = p.parse_args()
    result = tables(
        a.untimed,
        a.observations,
        a.builds,
        a.profiles,
        initial_observations=a.initial_observations,
        initial_builds=a.initial_builds,
    )
    for name, rows in result.items():
        write(a.output / (name + ".csv"), rows)
    for row in result["walk_strata"]:
        if row["mode"] == "median" and row["cap_bp"] == 20:
            print(row)
