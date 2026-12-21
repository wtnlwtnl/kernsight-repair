"""Within-task contrasts with a prespecified, originally unflagged alternative."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from records import check, rows
from score import write
from transport import HERE, MARGINS, acquire, benchmark_sensitivity, comparisons


def selected():
    base = {r["event"]: r for r in rows(HERE / "cases.csv")}
    extra = list(rows(HERE / "comparators.csv"))
    check(len(extra) == len(base) and set(base) == {r["event"] for r in extra}, "selection files")
    for r in extra:
        case = base[r["event"]]
        check(all(case[k] == r[k] for k in ("cell", "best", "other")), "tasks changed")
        if not r["comparator"]:
            check(r["reason"] == "no_unflagged_alternative" and not int(r["candidates"]), "reason")
            continue
        check(
            r["reason"] == "selected"
            and int(r["candidates"]) > 0
            and int(r["same_tier"])
            == int(r["tier_b"] == r["tier_c"])
            == int(int(r["same_tier_candidates"]) > 0)
            and r["comparator"] not in (case["best"], case["other"])
            and len({case["sha_" + k] for k in "pwab"} | {r["sha_c"]}) == 5,
            "comparator assignment",
        )
        yield case | r


def contrast(values, margin, conservative):
    x = comparisons(values, margin, conservative, extra=("ca", "cp", "bc"))
    x["c_two"] = x["ca"] * x["cp"]
    x["c_three"] = x["c_two"] * x["wp"]
    x["b_strict"] = x["bc"] * x["three"]
    x["b_only"] = x["three"] * (1 - x["c_three"])
    x["c_only"] = (1 - x["three"]) * x["c_three"]
    x["both"] = x["three"] * x["c_three"]
    x["neither"] = (1 - x["three"]) * (1 - x["c_three"])
    return x


def classify(cases, task):
    for item in cases:
        event = int(item["event"])
        for condition, data in task[event].items():
            for statistic in ("median",) if condition == "archive" else ("median", "range"):
                for margin in MARGINS:
                    yield dict(
                        event=event,
                        cell=item["cell"],
                        best=item["best"],
                        other=item["other"],
                        comparator=item["comparator"],
                        same_tier=item["same_tier"],
                        condition=condition,
                        statistic=statistic,
                        margin_bp=margin,
                        **{k: data[k].mid for k in "pwabc"},
                        **contrast(data, margin, statistic == "range"),
                    )


def summary(cases, outcomes):
    by = defaultdict(dict)
    for r in outcomes:
        by[r["condition"], r["statistic"], r["margin_bp"]][r["event"]] = r
    panels = {
        "all": {int(r["event"]) for r in cases},
        "same_tier": {int(r["event"]) for r in cases if int(r["same_tier"])},
        "same_tier_stats": {
            int(r["event"])
            for r in cases
            if all(int(r[k]) for k in ("same_tier", "diffstat_b", "diffstat_c"))
        },
    }
    for scope, members in panels.items():
        for (condition, statistic, margin), records in by.items():
            keys = members & records.keys()
            fields = "ba bp wp two three ca cp c_two c_three bc b_strict b_only c_only both neither".split()
            row = dict(
                scope=scope,
                condition=condition,
                statistic=statistic,
                margin_bp=margin,
                eligible=len(members),
                n=len(keys),
                missing=" ".join(map(str, sorted(members - keys))),
                **{k: sum(records[i][k] for i in keys) for k in fields},
            )
            check(
                sum(row[k] for k in ("b_only", "c_only", "both", "neither")) == len(keys)
                and row["three"] == row["both"] + row["b_only"]
                and row["c_three"] == row["both"] + row["c_only"],
                "paired classification",
            )
            yield row


def analyze(cases, observed, controlled, require_all=True):
    task, audit = acquire(cases, observed, controlled, extended=True)
    missing = [
        (k, name)
        for k, values in task.items()
        for name in ("original", "controlled")
        if name not in values
    ]
    if require_all:
        check(not missing, f"incomplete comparator data {missing}")
    events = list(classify(cases, task))
    return dict(
        comparator_tasks=[r for r in audit if r["role"] == "c"],
        paired=events,
        paired_summary=list(summary(cases, events)),
        paired_sensitivity=list(benchmark_sensitivity(cases, events, paired=True)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=HERE / "observations")
    p.add_argument("--controlled", type=Path, default=HERE / "controlled")
    p.add_argument("--output", type=Path, default=HERE / "results")
    p.add_argument("--partial", action="store_true")
    a = p.parse_args()
    results = analyze(list(selected()), a.observed, a.controlled, not a.partial)
    for name, table in results.items():
        if table:
            write(a.output / (name + ".csv"), table)
    for row in results["paired_summary"]:
        if row["scope"] == "all" and row["margin_bp"] == 0:
            print(
                row["condition"],
                row["statistic"],
                row["n"],
                {k: row[k] for k in ("b_only", "c_only", "both", "neither", "b_strict")},
            )
