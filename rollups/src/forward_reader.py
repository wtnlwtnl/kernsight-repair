"""Fixed post-plan Rust rollup interval. Use --check for the offline audit."""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime
from pathlib import Path

from field_check import SHA, verify_events
from records import ROOT, check

DAY = date(2026, 12, 22)
TERMS = (("rollup", "rollup"), ('"pull requests"', "pullrequests"))
FIRST = "2026-12-22T00:30:00Z"
END = "2026-12-22T11:00:00Z"
RETRIEVE = "2026-12-22T13:00:00Z"
RECORD = ROOT / "context/reader_live/forward.json"


def utc(s):
    """Input timestamps are GitHub merge times and second-precision UTC acquisition times."""
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


def frame(searches):
    check([s["term"] for s in searches] == [t for t, _ in TERMS], "wrong searches")
    incoming = {}
    for s in searches:
        check(utc(s["fetched"]) >= utc(RETRIEVE) and SHA.fullmatch(s["sha256"]), "search provenance")
        seen = set()
        for entry in s["items"]:
            n = entry["event"]
            when = utc(entry["merged"])
            check(n not in seen and when.date() == DAY, "wrong day or duplicated merge")
            seen.add(n)
            check(incoming.setdefault(n, entry) == entry, "disagreement on membership or time")
    return sorted(
        (
            r
            for r in incoming.values()
            if r["size"] is not None and utc(FIRST) <= utc(r["merged"]) < utc(END)
        ),
        key=lambda r: (r["merged"], r["event"]),
    )


def verify(doc):
    """Reapply the time filter, retain failed starts, then check decisions."""
    check(doc["day"] == str(DAY), "day")
    expected = frame(doc["searches"])
    actual = [{k: r[k] for k in ("event", "merged", "size")} for r in doc["events"]]
    check(actual == expected, "omitted or substituted rollup")
    return verify_events(doc, RETRIEVE)


def collect(root, offline):
    # Reuse both the original title search and the unchanged request order.
    from field_reader import details
    from github_events import TITLE, search
    from net import Cache, stamp

    check(offline or utc(stamp()) >= utc(RETRIEVE), "too early for the fixed snapshot")
    client = Cache(root, offline=offline, pause=2.0)
    searches = []
    for term, label in TERMS:
        replies = search(client, term, DAY, DAY)
        meta = json.loads((client.root / f"gh/frame/{label}-{DAY}.json.meta").read_bytes())
        items = []
        for n, pr in sorted(replies.items()):
            m = TITLE.search(pr["title"].strip())
            items.append(
                dict(event=n, merged=pr["pull_request"]["merged_at"], size=int(m[1]) if m else None)
            )
        searches.append(dict(term=term, items=items, fetched=meta["fetched"], sha256=meta["sha256"]))
    events = []
    for r in frame(searches):
        decision = details(client, r["event"], r["size"])
        events.append(dict(merged=r["merged"], **decision))
        print(r["event"], decision["status"], flush=True)
    return dict(day=str(DAY), searches=searches, events=events)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--check", type=Path, nargs="?", const=RECORD, help="read a published projection, no network"
    )
    p.add_argument(
        "--collect", type=Path, metavar="CACHE", help="two title searches and rollup checks"
    )
    p.add_argument("--output", type=Path)
    p.add_argument("--offline", action="store_true", help="with --collect use cached responses only")
    a = p.parse_args()
    if a.check:
        if a.collect or a.output or a.offline:
            p.error("--check is stand-alone")
        doc = json.loads(a.check.read_bytes())
    else:
        if not a.collect or not a.output or a.output.exists():
            p.error("supply --check or use --collect CACHE --output NEW_FILE")
        from net import put

        doc = collect(a.collect, a.offline)
        put(a.output, doc)
    results = verify(doc)
    print("Eligible", len(results), "of", *[len(s["items"]) for s in doc["searches"]])
    for row in results:
        print(row)


if __name__ == "__main__":
    main()
