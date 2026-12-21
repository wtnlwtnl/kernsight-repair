"""Audit recorded error markers, duplicate listings and conditional coverage."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from statistics import mean

from records import ARCHIVE, ROOT, check, rows
from score import write


def compute(archive, results):
    messages = Counter()
    touched = Counter()
    tables = {r["event"]: int(r["tables"]) for r in rows(archive / "events.csv")}
    many = Counter(r["event"] for r in rows(archive / "members.csv") if int(r["builds"]) > 1)
    for r in rows(archive / "comparisons.csv"):
        if r["event"] not in tables:
            continue
        errors = int(r["new_errors"] or 0)
        if errors:
            touched[r["event"]] += 1
            messages[r["event"]] += errors
    panels = {r["event"]: r for r in rows(results / "signals.csv") if r["domain"] == "exact"}
    records = []
    for r in rows(results / "cohort.csv"):
        event = r["event"]
        found = panels.get(event)
        check(int(r["complete"]) == int(found is not None), "panel membership")
        records.append(
            dict(
                event=event,
                n=int(r["n"]),
                d=int(r["d"]),
                complete=int(r["complete"]),
                tables=tables[event],
                duplicates=many[event],
                affected=touched[event],
                errors=messages[event],
                pr_differs=1 - int(r["diffstats_same"]),
                pilot=int(r["pilot"]),
                gain=int(found["gain"]) if found else None,
            )
        )
    groups = {
        "all": lambda x: True,
        "no_errors": lambda x: not x["affected"],
        "one_table": lambda x: x["tables"] == 1,
        "no_duplicates": lambda x: not x["duplicates"],
        "strict": lambda x: (
            x["tables"] == 1
            and not any(x[k] for k in ("affected", "duplicates", "pr_differs", "pilot"))
        ),
        "small": lambda x: x["n"] <= 10,
        "large": lambda x: x["n"] > 10,
    }
    checks = []
    for name, rule in groups.items():
        for low in (1, 2):
            subset = [r for r in records if rule(r) and r["d"] >= low]
            block = [r for r in subset if r["complete"]]
            checks.append(
                dict(
                    group=name,
                    min_d=low,
                    flagged=len(subset),
                    n=len(block),
                    d=sum(r["d"] for r in block),
                    any_gain=sum(r["gain"] > 0 for r in block),
                    mean=mean(r["gain"] / r["d"] for r in block),
                )
            )
    return records, checks


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, default=ARCHIVE)
    p.add_argument("--results", type=Path, default=ROOT / "results")
    args = p.parse_args()
    record, groups = compute(args.archive, args.results)
    write(args.results / "quality.csv", record)
    write(args.results / "quality_groups.csv", groups)
