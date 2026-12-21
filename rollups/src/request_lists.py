"""Read published benchmark lists linked by the archived per-member triage summaries."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from display_extract import TABLE, comments, digest
from records import ROOT, X86, Reader, check, rows
from score import write

LIST = re.compile(r"<summary>Running triage with (\d+) benchmarks?</summary>(.*?)</details>", re.S)
CATEGORIES = ("all", "some", "none", "unknown")


def parse(text):
    """A missing list has no implications for the scope of the member measurements."""
    found = LIST.findall(text)
    if not found:
        return None
    check(len(found) == 1, "multiple triage menus")
    n, body = found[0]
    items = [s.strip() for s in re.findall(r"^\* ([^\n]+)", body, re.M)]
    check(
        len(set(items)) == int(n) == len(items)
        and all(re.fullmatch(r"[A-Za-z0-9_.+-]+", s) for s in items),
        "invalid benchmark list",
    )
    return sorted(items)


def data(folder):
    grouped = defaultdict(dict)
    for r in rows(folder / "display.csv"):
        key = r["window"], int(r["event"])
        member = int(r["member"])
        check(member not in grouped[key], "duplicate request linkage")
        grouped[key][member] = r
    return grouped


def extract(folder, cache, later):
    for (window, event), members in sorted(data(folder).items()):
        available = {
            row["id"]: row
            for row in comments(cache if window == "main" else later, event)
            if row["user"]["login"] == "rust-timer"
        }
        wanted = defaultdict(list)
        for member, r in members.items():
            if r["site"] == "thread":
                wanted[int(r["comment"])].append((member, r))
        for ident, chosen in sorted(wanted.items()):
            body = available[ident]["body"]
            parts = TABLE.findall(body)
            for member, r in chosen:
                check(
                    any(
                        int(mid) == member and digest(section) == r["section_digest"]
                        for mid, section in parts
                    ),
                    "cannot locate summary",
                )
            entries = parse(body)
            yield dict(
                window=window,
                event=event,
                comment=ident,
                digest=digest(body),
                n=len(entries) if entries is not None else None,
                names=json.dumps(entries, separators=(",", ":")),
            )


def classify(lists, benchmark):
    if any(x is None for x in lists):
        return "unknown"
    n = sum(benchmark in x for x in lists)
    return "all" if n == len(lists) else "some" if n else "none"


def room(e, chosen, window):
    """If counts are exact, how many must be spent on targets even before reading a row?"""
    targets = set(e.flags())
    shared = e.common(k for k in e.whole if e.cells[k]["target"] == X86)
    other = Counter(e.cells[k]["category"] for k in shared if k not in targets)
    actual = Counter(e.cells[k]["category"] for k in targets)
    for meta, measurements in zip(e.meta, e.data, strict=True):
        member = meta.number
        row = chosen[member]
        room_for_row = Counter(
            e.cells[k]["category"]
            for k in measurements
            if e.cells[k]["target"] == X86 and k not in targets
        )
        if row["status"] not in ("counts", "none"):
            continue
        for category in ("primary", "secondary"):
            count = int(row[category])
            check(
                other[category] <= room_for_row[category]
                and count <= actual[category] + room_for_row[category],
                "total exceeds available configurations",
            )
            yield dict(
                window=window,
                event=e.pr,
                member=member,
                category=category,
                count=count,
                targets=actual[category],
                common_outside=other[category],
                forced=max(0, count - other[category]),
                row_outside=room_for_row[category],
                row_forced=max(0, count - room_for_row[category]),
            )


def strengthened(spare, chosen):
    """Stronger model with the size of each row's entire measurement support known.

    Only characterize panels where this changes anything. Prove that in such
    panels at most one row can match, and check if the entire union is forced.
    """
    if not any(r["row_forced"] for r in spare):
        return 0, 0
    possible = {r["member"] for r in spare if min(r["count"], r["targets"])}
    check(
        len(spare) == len(chosen) * 2 and len(possible) == 1,
        "additional case needs a multi-row optimization",
    )
    fixed = all(not min(r["count"], r["targets"]) or r["targets"] == r["row_forced"] for r in spare)
    return 1, int(fixed)


def observed(folder, spare):
    announcements = {}
    for r in rows(folder / "lists.csv"):
        key = r["window"], int(r["event"]), r["comment"]
        check(key not in announcements, "duplicate list")
        names = json.loads(r["names"])
        check(
            (names is None and not r["n"]) or names is not None and len(set(names)) == int(r["n"]),
            "size",
        )
        announcements[key] = None if names is None else frozenset(names)
    linked = data(folder)
    expected = {
        (window, event, r["comment"])
        for (window, event), entries in linked.items()
        for r in entries.values()
        if r["site"] == "thread"
    }
    check(set(announcements) == expected, "announcement coverage")
    for window, base in (("main", ROOT), ("later", ROOT / "later")):
        reader = Reader(base / "archive")
        for e in reader.cohort():
            if (window, e.pr) not in linked:
                continue
            chosen = linked.pop((window, e.pr))
            check(
                {m.number for m in e.meta} == set(chosen)
                and e.flags()
                and len(e.flags()) == len(e.common(e.flags())),
                "panel",
            )
            caps = list(room(e, chosen, window))
            changed, determined = strengthened(caps, chosen)
            spare.extend(dict(r, changed=changed, determined=determined) for r in caps)
            lists = [
                announcements[window, e.pr, r["comment"]] if r["site"] == "thread" else None
                for r in chosen.values()
            ]
            counts = defaultdict(Counter)
            for k, v in e.whole.items():
                if e.cells[k]["target"] != X86:
                    continue
                scope = classify(lists, e.cells[k]["benchmark"])
                missing = [i for i in range(len(lists)) if e.observed(i, k) is None]
                diff = any(k in e.data[i] for i in missing)
                counts[scope].update(
                    keys=1,
                    raised=int(v.hit()),
                    common=int(not missing),
                    missing_key=int(any(k not in e.data[i] for i in missing)),
                    different_base=int(diff),
                )
            for scope, z in sorted(counts.items()):
                yield dict(
                    window=window,
                    event=e.pr,
                    scope=scope,
                    rows=len(lists),
                    lists=sum(x is not None for x in lists),
                    distinct=len(set(lists) - {None}),
                    **z,
                    unavailable=z["keys"] - z["common"],
                )
    check(not linked, "unused display rows")


def report(records):
    for window in ("main", "later"):
        for scope in CATEGORIES:
            found = [r for r in records if r["window"] == window and r["scope"] == scope]
            yield dict(
                window=window,
                scope=scope,
                events=len(found),
                **{
                    k: sum(r[k] for r in found)
                    for k in (
                        "keys",
                        "raised",
                        "common",
                        "unavailable",
                        "missing_key",
                        "different_base",
                    )
                },
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ROOT / "context")
    p.add_argument("--output", type=Path, default=ROOT / "results")
    p.add_argument("--extract", type=Path, nargs=2, metavar=("ORIGINAL", "LATER"))
    opt = p.parse_args()
    if opt.extract:
        write(opt.input / "lists.csv", list(extract(opt.input, *opt.extract)))
    else:
        spare = []
        records = list(observed(opt.input, spare))
        write(opt.output / "lists_capacity.csv", spare)
        write(opt.output / "lists_panel.csv", records)
        summary = list(report(records))
        write(opt.output / "lists_summary.csv", summary)
        for row in summary:
            print(row["window"], row["scope"], row["common"], "/", row["keys"], "keys")
