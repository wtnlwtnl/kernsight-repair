"""Decompose detail costs by scope of summary lookup and tie-break information."""

from __future__ import annotations

from collections import defaultdict

from display import summaries
from gain_bounds import record
from records import ROOT, Reader, check, rows
from rust_reader import report
from score import write
from thread_check import PROJECTION, project, projection

GOALS = {
    "gain": ("sign_min", "display_sign"),
    "amount": ("exact_min", "capacity_exact"),
    "union": ("union_min", "union_cost"),
}


def screen():
    menus = projection(PROJECTION)
    reader_costs = {
        (r["window"], int(r["event"]), r["goal"]): int(r["opened"])
        for r in rows(ROOT / "results/thread_panels.csv")
        if r["trust"] == "verified"
    }
    rich = {(r["window"], int(r["event"])): r for r in rows(ROOT / "results/gain_panels.csv")}
    for window, folder in (("main", ROOT), ("later", ROOT / "later")):
        archive = Reader(folder / "archive")
        full = summaries(archive, window, ROOT / "context")
        for e in archive.cohort():
            if (window, e.pr) not in menus:
                continue
            listing = menus.pop((window, e.pr))[1:]
            whole = project(e, e.whole)
            data = {m.number: project(e, row) for m, row in zip(e.meta, e.data, strict=True)}
            member = [full[e.pr][m.number][0] for m in e.meta]
            thread = [
                (h["primary"], h["secondary"]) if h["primary"] is not None else None for h in listing
            ]
            check(
                all(t is None or t == p for t, p in zip(thread, member, strict=True)),
                "unmatched display",
            )
            ref = rich[window, e.pr]
            keys = {
                k for k, obs in whole.items() if obs[-1] and any(out[k][-1] for out in data.values())
            }

            def lookup(n, version, data=data):
                return data[n]

            for scope, header in (("thread", thread), ("extended", member)):
                checkref = (
                    record(window, e, header)[0] if thread != member and scope == "thread" else ref
                )
                for order in ("roster", "path"):
                    menu = []
                    for i in e.orders()[order]:
                        t = header[i] or (None, None)
                        menu.append(dict(listing[i], primary=t[0], secondary=t[1]))
                    for goal, (opt, actual) in GOALS.items():
                        reply = report(whole, menu, lookup, goal, "verified", len(menu))
                        value = reply["advice"]
                        target = int(ref["gain"])
                        correct = dict(
                            gain=value["additional_exists"] == (target > 0),
                            amount=value["additional_bounds"] == [target, target],
                            union=set(value["matched_keys"]) == keys,
                        )
                        n = len(reply["visited"])
                        check(
                            value["stop"] and correct[goal] and n >= int(checkref[opt]), "unsafe stop"
                        )
                        if order == "path":
                            check(n == int(checkref[actual]), "two algorithms differ with path ties")
                        if order == "roster" and scope == "thread":
                            check(n == reader_costs[window, e.pr, goal], "two readers differ")
                        yield dict(
                            window=window,
                            event=e.pr,
                            scope=scope,
                            tie=order,
                            goal=goal,
                            missing=header.count(None),
                            minimum=int(checkref[opt]),
                            details=n,
                            visited=" ".join(map(str, reply["visited"])),
                        )
    check(not menus, "remaining menus")


def aggregate(panel):
    by = defaultdict(list)
    for row in panel:
        by[row["window"], row["scope"], row["tie"], row["goal"]].append(row)
    for (window, scope, tie, goal), cases in sorted(by.items()):
        yield dict(
            window=window,
            scope=scope,
            tie=tie,
            goal=goal,
            panels=len(cases),
            **{k: sum(c[k] for c in cases) for k in ("missing", "minimum", "details")},
            optimal=sum(c["minimum"] == c["details"] for c in cases),
        )


if __name__ == "__main__":
    panels = list(screen())
    write(ROOT / "results/reader_inputs.csv", panels)
    write(ROOT / "results/reader_costs.csv", list(aggregate(panels)))
    print(len(panels), "comparisons of reader inputs")
