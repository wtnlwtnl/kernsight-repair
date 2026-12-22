"""Ex-ante guarantees on complete panels using only the same per-category caps."""

from __future__ import annotations

import argparse
import runpy
from pathlib import Path

from display import demand_order, summaries
from gain_bounds import Panel
from records import ROOT, Reader, check, rows
from score import write

budget = runpy.run_path(str(ROOT / "reserve.py"))["budget"]
TRACE = {
    "gain": ("display", "display_sign", "sign_min"),
    "amount": ("capacity", "capacity_exact", "exact_min"),
    "union": ("capacity", "union_cost", "union_min"),
}


def analyze_panel(window, event, headers, previous):
    keys = event.flags()
    hits, unknown = event.bits(keys)
    check(keys and not any(unknown), "complete data only")
    members = [str(m.number) for m in event.meta]
    primary = sum(1 << j for j, k in enumerate(keys) if event.cells[k]["category"] == "primary")
    path = event.orders()["path"]
    panel = Panel(headers, primary, len(keys), path)
    targets = {
        name: [str(key) for key in keys if event.cells[key]["category"] == name]
        for name in ("primary", "secondary")
    }
    check(sum(map(len, targets.values())) == len(keys), "category")
    for question, (policy, field, minimum) in TRACE.items():
        base = dict(window=window, event=event.pr, question=question, policy=policy)
        if question == "union":
            order = demand_order(path, headers, primary, len(keys), hits.__getitem__)
        else:
            walk = panel.walk(policy, hits.__getitem__)
            order = next(ix for ix, s in walk if (s.sign if question == "gain" else s.exact))
        check(len(order) == int(previous[field]), "replay differed")
        records = [
            dict(id=pr, counts=None if b is None else list(b))
            for pr, b in zip(members, headers, strict=True)
        ]
        prefix = []
        available = None
        redundant = 0
        for i in (*order, None):
            document = dict(targets=targets, rows=records)
            answer = budget(document)
            decision = answer["budgets"][question]
            forced = set(decision["rows"])
            check((i is None) == (not forced), "disagreement about terminal answer")
            if available is not None:
                check(forced <= available, "previously irrelevant query required")
            extra = {}
            last = forced
            for fault in ("one_count", "one_row"):
                robust = budget(document, fault.replace("_", "-"))["budgets"][question]
                extra[fault] = robust["guaranteed_views"]
                extra[fault + "_rows"] = " ".join(robust["rows"])
                wider = set(robust["rows"])
                check(last <= wider, "shared error should only introduce new requirements")
                last = wider
            useful = i is not None and members[i] in forced
            prefix.append(
                dict(
                    **base,
                    opened=answer["opened"],
                    unread=answer["unread"],
                    reserve=decision["guaranteed_views"],
                    rows=" ".join(decision["rows"]),
                    **extra,
                    next_pr=None if i is None else members[i],
                    next_in_reserve=None if i is None else int(useful),
                )
            )
            if i is not None:
                redundant += int(not useful)
                # Only after recording the bound make this particular result visible.
                available = forced - {members[i]}
                records[i]["matches"] = [str(k) for j, k in enumerate(keys) if hits[i] >> j & 1]
        actual = len(order)
        reserve = prefix[0]["reserve"]
        check(
            int(previous[minimum]) <= reserve and actual - redundant <= reserve, "inconsistent costs"
        )
        after = prefix[1]["reserve"] if actual else 0
        yield (
            dict(
                **base,
                n=len(hits),
                keys=len(keys),
                positive=previous["positive"],
                hindsight=int(previous[minimum]),
                observed=actual,
                redundant=redundant,
                reserve=reserve,
                after_one=after,
                first=int(bool(actual)),
                total_after_one=int(bool(actual)) + after,
            ),
            prefix,
        )


def report(panels):
    fields = (
        "n",
        "hindsight",
        "observed",
        "redundant",
        "reserve",
        "after_one",
        "first",
        "total_after_one",
    )
    for window in ("main", "later"):
        for q in TRACE:
            part = [r for r in panels if r["window"] == window and r["question"] == q]
            check(part, "absent comparison")
            yield dict(
                window=window,
                question=q,
                events=len(part),
                immediate=sum(x["reserve"] == 0 for x in part),
                strict_saving=sum(x["reserve"] > x["total_after_one"] for x in part),
                tight=sum(x["reserve"] == x["observed"] for x in part),
                **{f: sum(x[f] for x in part) for f in fields},
            )


def reassess(steps):
    """Re-price the same observations. No new reveals or simulated faults."""
    for window in ("main", "later"):
        for goal in TRACE:
            series = {}
            for item in steps:
                if (item["window"], item["question"]) == (window, goal):
                    series.setdefault(item["event"], []).append(item)
            for stage, index in (("before", 0), ("first", 1), ("stop", -1)):
                points = [path[min(index, len(path) - 1)] for path in series.values()]
                opened = sum(p["opened"] for p in points)
                original = sum(p["reserve"] for p in points)
                for allowance in ("one_count", "one_row"):
                    costs = [p[allowance] for p in points]
                    more = sum(costs) - original
                    yield dict(
                        window=window,
                        question=goal,
                        stage=stage,
                        allowance=allowance,
                        events=len(points),
                        spent=opened,
                        valid=original,
                        remaining=sum(costs),
                        total=opened + sum(costs),
                        extra=more,
                        increased=sum(c > p["reserve"] for c, p in zip(costs, points, strict=True)),
                        resolved=sum(v == 0 for v in costs),
                    )


def analyze():
    old = {(t["window"], int(t["event"])): t for t in rows(ROOT / "results/gain_panels.csv")}
    panels, steps = [], []
    for window, base in (("main", ROOT), ("later", ROOT / "later")):
        reader = Reader(base / "archive")
        headers = summaries(reader, window, ROOT / "context")
        for e in reader.cohort():
            keys = e.flags()
            if not keys or e.common(keys) != keys:
                continue
            caps = [headers[e.pr][m.number][0] for m in e.meta]
            for panel, trace in analyze_panel(window, e, caps, old.pop((window, e.pr))):
                panels.append(panel)
                steps.extend(trace)
    check(not old, "missing complete panel")
    return dict(
        reserve_panels=panels,
        reserve_steps=steps,
        reserve_summary=list(report(panels)),
        reserve_risk=list(reassess(steps)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "results")
    a = p.parse_args()
    for k, t in analyze().items():
        write(a.output / (k + ".csv"), t)
        print(k, len(t))
