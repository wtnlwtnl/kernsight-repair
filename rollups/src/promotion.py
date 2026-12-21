"""Compare fixed review-prioritized prefixes under common missing-data completions."""

from __future__ import annotations

from collections import defaultdict
from statistics import mean

from earlier import BUDGETS, OUT, archive
from partial import contrast
from records import LATE, PILOTS, Reader, check, rows
from score import write

PAIRS = (
    ("overlap", "path"),
    ("overlap", "availability"),
    ("overlap", "aggregate"),
    ("overlap", "any"),
    ("availability", "path"),
    ("aggregate", "path"),
    ("any", "path"),
    ("raw10", "path"),
    ("raw20", "path"),
    ("raw50", "path"),
)


def features(data, heading):
    count = sum(q.hit() for q in data.values())
    return dict(
        path=0,
        availability=int(bool(data)),
        aggregate=int(heading in ("mixed", "regression")),
        overlap=count,
        any=int(count > 0),
        **{
            f"raw{bp}": sum((q.b - q.a) * 10000 >= q.a * bp for q in data.values())
            for bp in (10, 20, 50)
        },
    )


def rankings(path, stats):
    return {label: sorted(path, key=lambda i: -stats[i][label]) for label in stats[0]}


def fixed(e, keys, meta, data, original):
    hits, unknown = e.bits(keys)
    available = 0
    by = []
    valid = set(keys)
    for m in e.meta:
        k = e.pr, m.number
        old = data[k]
        check(set(old) <= valid, "prior flags outside event")
        if k in meta:
            check(int(meta[k]["flags"]) == len(keys), "denominator drift")
        if old:
            available += 1
        by.append(features(old, meta.get(k, {}).get("overall", "")))
    order = rankings(e.orders()["path"], by)
    for b in BUDGETS:

        def names(indices):
            return " ".join(str(e.meta[i].number) for i in indices)

        if not any(unknown):
            for policy in ("path", "availability", "overlap"):
                check(
                    names(order[policy][:b]) == original[e.pr, policy, b],
                    "inconsistent complete order",
                )
        for left, right in PAIRS:
            x = order[left][:b]
            y = order[right][:b]
            bounds = contrast(hits, unknown, x, y)
            identical = set(x) == set(y)
            if identical:
                check(bounds.low == bounds.high == 0, "same prefix set")
            yield dict(
                event=e.pr,
                complete=int(not any(unknown)),
                available=int(bool(available)),
                late=int(e.row["merged"][:10] >= LATE),
                d=len(keys),
                left=left,
                right=right,
                budget=b,
                queries=len(x),
                left_set=names(x),
                right_set=names(y),
                same_set=int(identical),
                low=bounds.low,
                high=bounds.high,
            )


def summarize(data):
    groups = defaultdict(list)
    for row in data:
        labels = ["all", "complete" if row["complete"] else "incomplete"]
        if row["available"]:
            labels += [
                "available",
                "available_complete" if row["complete"] else "available_incomplete",
            ]
        if row["late"]:
            labels.append("late")
            if row["complete"]:
                labels.append("late_complete")
        if row["event"] not in PILOTS | {165760}:
            labels.append("without_examples")
            if row["complete"]:
                labels.append("complete_without_examples")
        for name in labels:
            groups[name, row["left"], row["right"], row["budget"]].append(row)
    for (group, left, right, b), sample in groups.items():
        yield dict(
            scope=group,
            left=left,
            right=right,
            budget=b,
            n=len(sample),
            same_set=sum(r["same_set"] for r in sample),
            exact=sum(r["low"] == r["high"] for r in sample),
            positive_min=sum(r["low"] > 0 for r in sample),
            positive_max=sum(r["high"] > 0 for r in sample),
            negative_min=sum(r["high"] < 0 for r in sample),
            negative_max=sum(r["low"] < 0 for r in sample),
            mean_low=mean(r["low"] / r["d"] for r in sample),
            mean_high=mean(r["high"] / r["d"] for r in sample),
        )


def analyze():
    ref = {
        (int(r["event"]), r["order"], int(r["rule"])): r["prefix"]
        for r in rows(OUT / "prior_replay.csv")
        if r["rule"].isdigit()
    }
    reader = Reader()
    probes, meta, data = archive(reader)
    observed = set()
    table = []
    for e in reader.cohort():
        keys = e.flags()
        if not keys:
            continue
        observed.update((e.pr, m.number) for m in e.meta)
        table.extend(fixed(e, keys, meta, data, ref))
    check(set(probes) == observed, "review universe not complete")
    summary = list(summarize(table))
    return table, summary


if __name__ == "__main__":
    tab, summary = analyze()
    write(OUT / "prior_bounds.csv", tab)
    write(OUT / "prior_limits.csv", summary)
    for r in summary:
        if r["budget"] == 1 and (
            r["scope"] in ("all", "complete") or (r["left"], r["right"]) == ("overlap", "path")
        ):
            print(
                r["scope"],
                r["n"],
                r["left"],
                r["right"],
                r["same_set"],
                round(100 * r["mean_low"], 3),
                round(100 * r["mean_high"], 3),
            )
