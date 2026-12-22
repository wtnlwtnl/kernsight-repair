"""Trace the 158 alerts of Rust #165760 to #166264 and its actual integration batch."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from records import DIMS, ROOT, Reader, check, rows
from score import write
from transfer_inputs import selected

HERE = ROOT / "repair/indexed"
LATER = ROOT / "controls/166613"
MEMBER = 166264
EARLY = 164217
GROUPS = {"issue-58319": 6, "unused-warnings": 3, "include-blob": 4}
BACKGROUNDS = {"parent": ("0000", "0010", "split-p"), "others": ("1101", "1111", "split-w")}
SPLITS = {"split-p": "0000", "split-w": "1101"}


def workloads():
    prior = {n: r for n, r in selected().items() if str(EARLY) in r["matches"].split()}
    current = {int(r["cell"]): r for r in rows(LATER / "menu.csv")}
    check(
        len(prior) == 9 and len(current) == 4 and not (prior.keys() & current.keys()),
        "configuration sets",
    )
    tasks = prior | current
    check(Counter(r["benchmark"] for r in tasks.values()) == GROUPS, "workload families")
    check(
        {r["scenario"] for r in tasks.values()} == {"full", "incr-full"}
        and {r["profile"] for r in tasks.values()} == {"check", "opt", "debug"},
        "compilation settings",
    )
    return tasks


def historical():
    data = {e.pr: e for e in Reader().cohort() if e.pr in (165760, 166613)}
    a, b = data[165760], data[166613]
    check(
        a.row["version"] == "6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b"
        and b.row["version"] == "063219d04d8b3428506da3d8585c0221c07ca15b",
        "integrations",
    )
    check(b.meta[2].number == MEMBER, "upstream PR")
    i = [m.number for m in a.meta].index(EARLY)
    lead = [m.number for m in a.meta].index(165458)
    keys = a.flags()
    check(a.common(keys) == keys and len(keys) == 158, "initial panel")
    subset = workloads()
    for key in sorted(keys):
        first = a.observed(i, key)
        shared = first.hit() and a.observed(lead, key).hit()
        engine = "b_plus_a" if shared else "b_extra" if first.hit() else "other"
        whole = b.whole.get(key)
        alone = b.observed(2, key) if whole else None
        cell = a.cells[key]
        if key in subset:
            check(all(subset[key][n] == cell[n] for n in DIMS), "workload mapping")
        for role, point in (("isolated", alone), ("batch", whole)):
            for threshold in (0, 20):
                details = dict(
                    cell=key,
                    **{n: cell[n] for n in DIMS},
                    group=engine,
                    matched=int(first.hit()),
                    selected=int(key in subset and first.hit()),
                    role=role,
                    bp=threshold,
                    first_parent=first.a,
                    first_b=first.b,
                    present=int(point is not None),
                )
                if point is None:
                    yield dict(
                        **details, later_parent="", later_value="", down="", up="", delta_bp=""
                    )
                else:
                    yield dict(
                        **details,
                        later_parent=point.a,
                        later_value=point.b,
                        down=int(point.hit(threshold, -1)),
                        up=int(point.hit(threshold)),
                        delta_bp=10000 * point.shift,
                    )


def summarize(data):
    for bp in (0, 20):
        for role in ("isolated", "batch"):
            frame = [r for r in data if r["role"] == role and r["bp"] == bp]
            check(
                Counter(r["group"] for r in frame) == {"b_plus_a": 4, "b_extra": 31, "other": 123},
                "match counts",
            )
            groups = {
                "all_b": [r for r in frame if r["matched"]],
                "b_extra": [r for r in frame if r["group"] == "b_extra"],
                "b_plus_a": [r for r in frame if r["group"] == "b_plus_a"],
                "other": [r for r in frame if not r["matched"]],
                "selected": [r for r in frame if r["selected"]],
            }
            for group, part in groups.items():
                available = [r for r in part if r["present"]]
                reduced = [r for r in available if r["down"]]
                yield dict(
                    bp=bp,
                    role=role,
                    group=group,
                    n=len(part),
                    available=len(available),
                    down=len(reduced),
                    up=sum(x["up"] for x in available),
                    names=len({r["benchmark"] for r in part}),
                    observed_names=len({r["benchmark"] for r in available}),
                    reduced_names=len({r["benchmark"] for r in reduced}),
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=HERE / "results")
    a = p.parse_args()
    history = list(historical())
    groups = list(summarize(history))
    write(a.output / "later_cells.csv", history)
    write(a.output / "later_summary.csv", groups)
    print("Matched versus remaining alerts, retaining missing keys and the threshold in basis points")
    for r in groups:
        if r["group"] in ("all_b", "other"):
            print(
                " ".join(
                    str(r[key]) for key in ("role", "bp", "group", "n", "available", "down", "up")
                )
            )
