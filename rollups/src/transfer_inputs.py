"""Recreate the workload choice for the source-edit transfer exercise from the frozen service."""

from __future__ import annotations

import argparse
import random
from collections import Counter
from pathlib import Path

from records import DIMS, ROOT, X86, Reader, check, rows
from score import write

BASE = ROOT / "repair/transfer"
EVENT = 165760
LEADER = 165458
LIMIT = 1_000_000_000
LLVM = "0d1a2a64b965479253df2c104e97e4fc4e730bb774bd77fdf57dc32d3c0cf842"
CARGO = "35199fd1051ea2c95dbdc2924fcdb332242fb3af68851366a56d45f920a1988a"
LABELS = ("parent", "whole", "replacement", "both", "joint")
GROUPS = ("leader", "overlap", "additional", "unmatched")
REMOVALS = {
    "drop-a": "Z-111",
    "drop-b": "A-011",
    "drop-c": "A-101",
    "drop-d": "A-110",
    "chosen": "R-010",
}
FACTORIAL = {"parent": "parent-0", "whole": "A-111", "replacement": "R-111", **REMOVALS}


def classify(members, leader=LEADER):
    if not members:
        return "unmatched"
    if leader not in members:
        return "additional"
    return "leader" if len(members) == 1 else "overlap"


def schedule(label, items):
    check(label in LABELS or label in REMOVALS or label in {"fuse", "inline"}, "source state")
    keys = sorted(items)
    random.Random(f"{EVENT}:transfer:{label}").shuffle(keys)
    return keys


def extension():
    """Remaining cells at the same budget. Preserve the existing selection and positions."""
    original = selected()
    names = {r["benchmark"] for r in original.values()}
    items = {int(r["cell"]): r for r in rows(BASE / "menu.csv") if r["reason"] == "other_leader"}
    check(not (items.keys() & original.keys()) and len(items) == 27, "new cells")
    check(
        all(
            int(r["parent"]) <= LIMIT
            and r["matches"] == str(LEADER)
            and r["target"] == X86
            and r["backend"] == "llvm"
            and r["frontend_threads"] == "1"
            and r["benchmark"] in names
            for r in items.values()
        ),
        "changed extension",
    )
    return items


def sample(candidates, limit=LIMIT):
    singly = {}
    for row in candidates:
        if row["parent"] > limit or row["group"] != "leader":
            continue
        name = row["benchmark"]
        key = row["parent"], row["cell"]
        if name not in singly or key < singly[name]:
            singly[name] = key
    for row in candidates:
        if row["parent"] > limit:
            reason = "above_limit"
        elif row["group"] != "leader":
            reason = "all_other"
        elif singly[row["benchmark"]] == (row["parent"], row["cell"]):
            reason = "cheapest_leader"
        else:
            reason = "other_leader"
        yield dict(**row, reason=reason, selected=int(reason in ("all_other", "cheapest_leader")))


def choose():
    e = next(r for r in Reader().cohort() if r.pr == EVENT)
    check(
        e.row["base"] == "b6c79e88af6825838aed7c6a159e7e0b00259443"
        and e.row["version"] == "6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b",
        "unexpected parent or rollup",
    )
    flagged = e.flags()
    check(len(e.common(flagged)) == len(flagged) == 158, "complete panel")
    records = []
    for cell in sorted(flagged):
        item = e.cells[cell]
        matches = [m.number for i, m in enumerate(e.meta) if e.observed(i, cell).hit()]
        records.append(
            dict(
                event=e.pr,
                cell=cell,
                **{d: item[d] for d in DIMS},
                category=item["category"],
                parent=e.whole[cell].a,
                whole=e.whole[cell].b,
                matches=" ".join(map(str, matches)),
                group=classify(matches),
            )
        )
    check(
        Counter(v for r in records for v in r["matches"].split()).most_common(1)
        == [(str(LEADER), 81)],
        "leader",
    )
    menu = list(sample(records))
    check(
        Counter(d["reason"] for d in menu)
        == {"above_limit": 100, "cheapest_leader": 15, "other_leader": 27, "all_other": 16},
        "selection",
    )
    return menu


def selected():
    result = {int(r["cell"]): r for r in rows(BASE / "menu.csv") if int(r["selected"])}
    check(
        Counter(r["group"] for r in result.values())
        == {"leader": 15, "additional": 8, "overlap": 5, "unmatched": 3},
        "transfer groups",
    )
    check(
        all(
            r["target"] == X86 and r["backend"] == "llvm" and r["frontend_threads"] == "1"
            for r in result.values()
        ),
        "unsupported variant",
    )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=BASE / "menu.csv")
    args = p.parse_args()
    data = choose()
    write(args.output, data)
    print("Selected", sum(r["selected"] for r in data), "of", len(data))
    if args.output.resolve() == (BASE / "menu.csv").resolve():
        print("Benchmarks", len(set(r["benchmark"] for r in selected().values())))
