"""Recount the three outcome-selected repeats. Keep both installations of Fuse separate."""

from __future__ import annotations

import argparse
from pathlib import Path

from early_sites import FUSION, HERE, PANEL, builds, decisions, extend, linking
from fusion_results import shifts
from records import check
from score import write
from transfer_inputs import extension, schedule, selected
from transfer_results import exceeds, read, sample_cost

ORDERS = {201: "FIPR", 596: "IRFP", 603: "PFRI"}
LABELS = dict(P="parent", F="fuse", R="fuse", I="inline")
CAP = 20


def screen(rows):
    """Select the union of median changes and unresolved original comparisons."""
    out = set()
    for r in rows:
        if r["cap_bp"] != CAP:
            continue
        if r["mode"] == "median":
            include = r["regained"] or r["lost"]
        else:
            check(r["mode"] == "range", "unknown aggregation")
            include = r["uncertain"] or not (r["fuse_pass"] or r["fuse_fail"])
        if include:
            out.add(r["cell"])
    return out


def compare(value, base):
    low, mid, high = shifts(value, base)
    return dict(
        low_bp=low,
        mid_bp=mid,
        high_bp=high,
        median="over" if exceeds(value.mid, base.mid, CAP) else "within",
        all_pairs=(
            "over"
            if exceeds(value.low, base.high, CAP)
            else "within"
            if not exceeds(value.high, base.low, CAP)
            else "uncertain"
        ),
    )


def inventory(folder):
    """The repeated Fuse control has the same files but came from a second archive."""
    files = {}
    for k, order in ORDERS.items():
        check(sorted(order) == sorted(LABELS), "expected four versions")
        for role in order:
            sub = "rebuilt" if role == "R" else "original"
            files[k, role] = folder / sub / f"{LABELS[role]}-{k}.json"
    check(set(folder.rglob("*.json")) == set(files.values()), "incomplete or unexpected repeat")
    return files


def report(folder):
    files = inventory(folder)
    control, update = builds(HERE)
    rebuilt = read(HERE / "builds/fuse.json")
    check(rebuilt["pack"] != control["pack"], "expected independently packaged controls")
    packages = dict(P=read(PANEL / "builds/parent.json"), F=control, R=rebuilt, I=update)
    _, original = extend(HERE, update)
    check(screen(decisions(original)) == ORDERS.keys(), "selection rule changed")
    initial, added = selected(), extension()
    items = initial | added
    sources = read(PANEL / "inputs.json")
    cursor = max(read(f)["ended"] for f in (HERE / "observations").glob("*.json"))
    argv, tools, data = {}, set(), {}
    counts = []
    for (k, role), path in files.items():
        label = LABELS[role]
        previous = (
            (PANEL if k in initial else FUSION) if role == "P" else HERE if role == "I" else FUSION
        )
        menu = (initial if k in initial else added) if role == "P" else items
        position = schedule(label, menu).index(k) + 1
        old = read(previous / "observations" / path.name)
        raw = read(path)
        check(cursor <= raw["started"], "new records out of order or overlapping")
        cursor = raw["ended"]
        check(raw["cpu"] == old["cpu"] == [3], "wrong processor")
        check(linking(raw) == linking(old) and raw["tool"] == old["tool"], "changed output")
        # Only the later replay uses R. The first panel predates the second build.
        first_build = control if role == "R" else packages[role]
        _, prior = sample_cost(label, k, position, first_build, items[k], old, sources, argv, tools)
        check(original[k][label] == prior, "initial value")
        command, value = sample_cost(
            label, k, position, packages[role], items[k], raw, sources, argv, tools
        )
        check(len(tools) == 1, "profiler")
        data[k, role] = value
        counts.append(dict(cell=k, order=ORDERS[k], role=role, command=command, **value._asdict()))
    rows = []
    for k in ORDERS:
        for base, role in ("PF", "PR", "PI", "FR", "FI", "RI"):
            rows.append(dict(cell=k, base=base, role=role, **compare(data[k, role], data[k, base])))
    return {"counts": counts, "comparisons": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measured", type=Path, default=HERE / "threshold")
    parser.add_argument("--output", type=Path, default=HERE / "results")
    args = parser.parse_args()
    tables = report(args.measured)
    for key, values in tables.items():
        write(args.output / f"boundary_{key}.csv", values)
    print(*[r for r in tables["comparisons"] if r["base"] == "P"], sep="\n")
