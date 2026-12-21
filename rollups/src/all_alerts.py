"""Test the public summary reader on every flagged event, including incomplete data."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from bounds import gain_bounds, union_masks
from display_extract import comments
from records import DIMS, ROOT, Reader, check, rows
from rust_reader import adviser, key_name, report, summaries
from score import write
from thread_check import PROJECTION, project, projection

GAPS = ROOT / "context/incomplete_menu.csv"
GOALS = ("gain", "amount", "union")


def capture(e, cache):
    try:
        return summaries(e.row["base"], [m.number for m in e.meta], comments(cache, e.pr))
    except ValueError as exc:
        if str(exc) != "need one unambiguous complete unrolled-build table":
            raise
        return [
            dict(
                member=m.number,
                version="",
                table=None,
                comment=None,
                status="no_table",
                primary=None,
                secondary=None,
            )
            for m in e.meta
        ]


def load_gaps(path):
    data = defaultdict(list)
    for r in rows(path):
        i = r.pop("window"), int(r.pop("event"))
        for k in ("member", "table", "comment", "primary", "secondary"):
            r[k] = int(r[k]) if r[k] else None
        data[i].append(r)
    return data


def join(reader, e, menu):
    check([r["member"] for r in menu] == [m.number for m in e.meta], "roster mismatch")
    check(len({r["table"] for r in menu}) == 1, "table mismatch")
    for r in menu:
        ref = reader.members[e.pr][r["member"]]
        if r["table"] is None:
            check(
                r["status"] == "no_table" and r["primary"] is r["secondary"] is None,
                "unexpected count",
            )
            continue
        check(r["version"] == ref["version"] and r["version"], "unexpected version")
        check(str(r["table"]) == ref["table_id"], "different table")
        check((r["primary"] is None) == (r["secondary"] is None), "incomplete counts")


def fully_observed(state, menu, values, supported):
    # A manifest oracle opens every supported row, even when a certificate
    # could already be derived. It never opens an unsupported row.
    for r, h in zip(state["rows"], menu, strict=True):
        n = h["member"]
        if n in supported:
            all_keys = state["targets"]["primary"] + state["targets"]["secondary"]
            r["matches"] = [k for k in all_keys if values[n][k][2]]
    return state


def judge(goal, answer, extent, known):
    """Check certificates against every completion of retained observations."""
    lo, hi = extent.gain_low, extent.gain_high
    fixed = {
        "gain": lo > 0 or hi == 0,
        "amount": lo == hi,
        "union": extent.covered_low == extent.covered_high,
    }[goal]
    if not answer or not answer["stop"]:
        return fixed, None
    if goal == "gain":
        same = answer["additional_exists"] == (lo > 0)
    elif goal == "amount":
        same = answer["additional_bounds"] == [lo, hi]
    else:
        same = set(answer["matched_keys"]) == known
    return fixed, fixed and same


def evaluate(e, window, menu):
    flags = e.flags()
    hits, unknown = e.bits(flags)
    extent = gain_bounds(hits, unknown)
    observed = union_masks(hits)
    keys = [key_name([e.cells[i][k] for k in DIMS]) for i in flags]
    known = {k for j, k in enumerate(keys) if observed >> j & 1}
    target = project(e, e.whole)
    values = {m.number: project(e, data) for m, data in zip(e.meta, e.data, strict=True)}
    supported = {
        n
        for n, record in values.items()
        if all(k in record and record[k][:2] == target[k][:2] for k in keys)
    }
    check(
        supported == {m.number for m, u in zip(e.meta, unknown, strict=True) if not u},
        "different support",
    )
    ids = {h["member"]: h["version"] for h in menu}
    masked = [h if h["member"] in supported else dict(h, primary=None, secondary=None) for h in menu]
    suspect = [h["member"] for h in menu if h["member"] not in supported and h["primary"] is not None]
    unlisted = not menu[0]["table"]
    base = dict(
        window=window,
        event=e.pr,
        complete=int(not any(unknown)),
        d=len(keys),
        members=len(menu),
        supported=len(supported),
        no_table=int(unlisted),
        missing=sum(h["primary"] is None for h in menu),
        unsupported_counts=len(suspect),
    )
    for goal in GOALS:
        for mode in ("public", "masked", "all_supported"):
            calls = []

            def query(n, version, calls=calls):
                check(n not in calls and version == ids[n], "invalid query")
                calls.append(n)
                if not values[n]:
                    raise OSError("absent from archive")
                return values[n]

            answer = None
            failed = None
            if not unlisted:
                listing = menu if mode == "public" else masked
                run = report(
                    target,
                    listing,
                    query,
                    goal,
                    "verified",
                    0 if mode == "all_supported" else len(menu),
                )
                answer = run["advice"]
                if mode == "all_supported":
                    state = fully_observed(run["state"], listing, values, supported)
                    answer = adviser["advise"](state, goal)
                    calls.extend(h["member"] for h in listing if h["member"] in supported)
                elif run["problem"]:
                    failed = calls[-1]
                    check(failed not in supported and not answer["stop"], "unexpected lookup failure")
            verdict = int(answer is not None and answer["stop"])
            fixed, correct = judge(goal, answer, extent, known)
            if mode != "public" or not suspect:
                check(correct is not False, "unsupported certificate")
            yield dict(
                **base,
                goal=goal,
                mode=mode,
                decided=verdict,
                first_block=failed,
                opened=len(calls) - int(failed is not None),
                order=" ".join(map(str, calls)),
                conditional_only=int(correct is False),
                verified=int(correct is True),
                with_all_cells=int(fixed),
                lower=extent.gain_low,
                upper=extent.gain_high,
            )


def aggregate(results):
    groups = defaultdict(list)
    for r in results:
        for label in ("all", "complete" if r["complete"] else "incomplete"):
            groups[r["window"], label, r["goal"], r["mode"]].append(r)
    for (window, label, goal, mode), group in groups.items():
        yield dict(
            window=window,
            scope=label,
            goal=goal,
            mode=mode,
            events=len(group),
            **{
                k: sum(row[k] for row in group)
                for k in (
                    "members",
                    "supported",
                    "no_table",
                    "missing",
                    "unsupported_counts",
                    "opened",
                    "decided",
                    "conditional_only",
                    "verified",
                    "with_all_cells",
                )
            },
            multi_flag=sum(row["d"] > 1 for row in group),
            multi_resolved=sum(row["d"] > 1 and row["verified"] for row in group),
            one_flag=sum(row["d"] == 1 for row in group),
            one_resolved=sum(row["d"] == 1 and row["verified"] for row in group),
            blocked=sum(row["first_block"] is not None for row in group),
        )


def run(caches=None):
    complete = projection(PROJECTION)
    gaps = {} if caches else load_gaps(GAPS)
    export = []
    results = []
    for i, (window, root) in enumerate((("main", ROOT), ("later", ROOT / "later"))):
        reader = Reader(root / "archive")
        for e in reader.cohort():
            flags = e.flags()
            if not flags:
                continue
            if len(e.common(flags)) == len(flags):
                menu = complete.pop((window, e.pr))[1:]
            else:
                menu = capture(e, caches[i]) if caches else gaps.pop((window, e.pr))
                export.extend(dict(window=window, event=e.pr, **h) for h in menu)
            join(reader, e, menu)
            results.extend(evaluate(e, window, menu))
    check(not complete and not gaps, "unknown menus")
    return export, results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture", type=Path, nargs=2, metavar=("MAIN", "LATER"))
    p.add_argument("--output", type=Path, default=ROOT / "results")
    args = p.parse_args()
    if args.capture and args.output.resolve() == (ROOT / "results").resolve():
        p.error("capture in a new directory")
    export, results = run(args.capture)
    if args.capture:
        write(args.output / "incomplete_menu.csv", export)
    write(args.output / "all_alerts_panels.csv", results)
    totals = list(aggregate(results))
    write(args.output / "all_alerts.csv", totals)
    for r in totals:
        if r["scope"] == "incomplete":
            print(
                r["window"],
                r["goal"],
                r["mode"],
                r["verified"],
                "/",
                r["events"],
                "all cells",
                r["with_all_cells"],
                "blocked",
                r["blocked"],
                "lack table",
                r["no_table"],
            )
