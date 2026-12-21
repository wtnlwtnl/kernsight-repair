"""Sensitivity to comment timing, bot triage directives and stale review evidence."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from statistics import mean

from earlier import archive
from later import member_decisions
from partial import contrast
from promotion import rankings
from records import ROOT, Reader, check, rows
from score import write

AUDIT = ROOT / "context/chronology.csv"
LEVEL = {"none": 0, "iffy": 1, "never": 2}
BASELINES = (
    "path",
    "eligible_warning",
    "eligible_mode",
    "ever_warned",
    "latest_heading",
    "roster",
    "churn",
)


def visible(audit, merged):
    for k in ("present", "bot", "same_created", "same_body"):
        if audit[k] != "1":
            return False
    if not audit["updated"]:
        return False
    created, updated, end = map(datetime.fromisoformat, (audit["created"], audit["updated"], merged))
    if not created <= updated < end:
        return False
    return not audit["edited"] or created <= datetime.fromisoformat(audit["edited"]) < end


def audit_reports(reader, folder, window):
    prior = list(rows(folder / "reports.csv"))
    timestamps = [r for r in rows(AUDIT) if r["window"] == window]
    check(len(timestamps) == len(prior), "comment inventory")
    seen = set()
    for r, q in zip(prior, timestamps, strict=True):
        for key in ("event", "member", "comment", "created"):
            check(r[key] == q[key], "timestamp join")
        n, m = int(r["event"]), int(r["member"])
        check((m, r["comment"]) not in seen, "duplicate timing")
        seen.add((m, r["comment"]))
        yield dict(
            window=window,
            event=n,
            member=m,
            comment=int(r["comment"]),
            created=r["created"],
            label=r["overall"],
            selected=int(r["selected"]),
            directive=q["directive"],
            visible=int(visible(q, reader.events[n]["merged"])),
        )


def additions(docs, overlap):
    kept = [r for r in docs if r["selected"]]
    check(len(kept) <= 1 and (not overlap or kept), "chosen report")
    status = LEVEL[kept[0]["directive"]] if kept else 0
    last = max(docs, key=lambda x: (x["created"], x["comment"])) if docs else None
    return dict(
        timed=overlap if kept and kept[0]["visible"] else 0,
        eligible_mode=status,
        eligible_warning=int(status != 0),
        ever_warned=int(any(LEVEL[r["directive"]] for r in docs)),
        latest_heading=int(bool(last) and last["label"] in ("mixed", "regression")),
    )


def audit_one(folder, window):
    reader = Reader(folder / "archive")
    probes, meta, previous = archive(reader, folder / "tries")
    docs = defaultdict(list)
    notes = list(audit_reports(reader, folder / "tries", window))
    for x in notes:
        docs[x["event"], x["member"]].append(x)
    pairs = []
    used = set()
    for e in reader.cohort():
        keys = sorted(e.flags())
        if not keys:
            continue
        hits, unknown = e.bits(keys)
        stats, _ = member_decisions(e, keys, meta, previous)
        for m, row in zip(e.meta, stats, strict=True):
            key = (e.pr, m.number)
            used.add(key)
            row.update(additions(docs[key], row["overlap"]))
        order = rankings(e.orders()["path"], stats)
        order.update(e.orders())
        first = order["overlap"][0]
        for a, b in (
            [("overlap", k) for k in BASELINES]
            + [(k, "path") for k in BASELINES[1:]]
            + [("timed", "path"), ("overlap", "timed")]
        ):
            i, j = order[a][0], order[b][0]
            lo, hi = contrast(hits, unknown, [i], [j])
            pairs.append(
                dict(
                    window=window,
                    event=e.pr,
                    d=len(keys),
                    complete=int(not any(unknown)),
                    overlap_changed=int(first != order["path"][0]),
                    first_mode=stats[first]["eligible_mode"],
                    left=a,
                    right=b,
                    left_pr=e.meta[i].number,
                    right_pr=e.meta[j].number,
                    changed=int(i != j),
                    low=lo,
                    high=hi,
                )
            )
    check(used == set(probes), "prior support")
    return pairs, notes


def summarize(comparisons):
    index = defaultdict(list)
    for row in comparisons:
        scopes = ["all"]
        if row["complete"]:
            scopes.append("complete")
        if row["overlap_changed"] and row["first_mode"] != LEVEL["never"]:
            scopes.append("changed_without_never")
        for scope in scopes:
            index[row["window"], row["left"], row["right"], scope].append(row)
    for (window, a, b, scope), group in index.items():
        yield dict(
            window=window,
            scope=scope,
            left=a,
            right=b,
            n=len(group),
            changed=sum(r["changed"] for r in group),
            unknown=sum(r["low"] != r["high"] for r in group),
            wins_forced=sum(r["low"] > 0 for r in group),
            losses_forced=sum(r["high"] < 0 for r in group),
            mean_low=mean(r["low"] / r["d"] for r in group),
            mean_high=mean(r["high"] / r["d"] for r in group),
        )


def main():
    all_pairs = []
    for window, folder in (("main", ROOT), ("later", ROOT / "later")):
        pairs, notes = audit_one(folder, window)
        all_pairs += pairs
        for docs in (notes, [r for r in notes if r["selected"]]):
            print(
                window,
                len(docs),
                "reports,",
                sum(r["visible"] for r in docs),
                "visible",
                {k: sum(r["directive"] == k for r in docs) for k in LEVEL},
            )
    write(ROOT / "results/chronology_pairs.csv", all_pairs)
    write(ROOT / "results/chronology_limits.csv", list(summarize(all_pairs)))


if __name__ == "__main__":
    main()
