"""Audit timing and directives on already identified Rust review reports."""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

import requests

from net import digest, put, stamp
from records import ROOT, check, rows
from rosters import query
from score import write


def fields(before):
    after = "" if before is None else ",before:" + json.dumps(before)
    return (
        "number comments(last:50" + after + "){pageInfo{hasPreviousPage startCursor}"
        " nodes{databaseId createdAt updatedAt lastEditedAt author{login} body}}"
    )


def locate(session, batch, wanted):
    # Filter in memory. Never cache other participants' remarks.
    data = query(session, batch, fields(None))
    for m in batch:
        records = {}
        notes = data["p" + str(m)]["comments"]
        while True:
            for row in notes["nodes"]:
                cid = str(row["databaseId"])
                if cid in wanted[m]:
                    records[cid] = row
            page = notes["pageInfo"]
            if len(records) == len(wanted[m]) or not page["hasPreviousPage"]:
                break
            notes = query(session, [m], fields(page["startCursor"]))["p" + str(m)]["comments"]
        yield m, records


def directives(body):
    hits = re.findall(r"(?mi)^\s*@bors\s+rollup=(never|iffy)\b", body)
    check(len(hits) < 2, "multiple priorities")
    return hits[0].lower() if hits else "none"


def audit(location, cache, late, offline):
    source = ROOT / "later" if late else ROOT
    reports = list(rows(source / "tries/reports.csv"))
    wanted = defaultdict(set)
    for row in reports:
        wanted[int(row["member"])].add(row["comment"])
    sub = "later" if late else "main"

    def target(m):
        return location / sub / (str(m) + ".json")

    remaining = sorted(m for m in wanted if not target(m).exists())
    if remaining and not offline:
        print(
            sub, len(reports), "reports on", len(wanted), "PRs", len(remaining), "pending", flush=True
        )
        token = os.environ.get("GH_TOKEN") or os.environ["GITHUB_TOKEN"]
        with requests.Session() as session:
            session.headers.update(
                {
                    "Authorization": "Bearer " + token,
                    "User-Agent": "kernsight-repair-rollup-study/1.0",
                }
            )
            for i in range(0, len(remaining), 10):
                batch = remaining[i : i + 10]
                for m, known in locate(session, batch, wanted):
                    items = {}
                    for c, row in known.items():
                        items[c] = dict(
                            created=row["createdAt"],
                            updated=row["updatedAt"],
                            edited=row["lastEditedAt"] or "",
                            bot=int((row["author"] or {}).get("login") == "rust-timer"),
                            body_sha=digest(row["body"].encode()),
                        )
                    put(target(m), dict(fetched=stamp(), items=items))
                print(sub, min(i + 10, len(remaining)), flush=True)
    result = []
    for row in reports:
        m = int(row["member"])
        c = row["comment"]
        original = json.loads((cache / "members" / (str(m) + ".json")).read_bytes())["notifications"]
        saved = next(v for v in original if str(v["databaseId"]) == c)
        check(saved["createdAt"] == row["created"], "original snapshot date changed")
        live = json.loads(target(m).read_bytes())
        entry = live["items"].get(c, {})
        h = digest(saved["body"].encode())
        result.append(
            dict(
                window=sub,
                event=row["event"],
                member=m,
                comment=c,
                created=row["created"],
                updated=entry.get("updated", ""),
                edited=entry.get("edited", ""),
                fetched=live["fetched"],
                present=int(bool(entry)),
                bot=entry.get("bot", ""),
                same_created=int(entry.get("created") == row["created"]),
                same_body=int(entry.get("body_sha") == h),
                body_sha=h,
                directive=directives(saved["body"]),
            )
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("cache", "later", "audit"):
        p.add_argument(key, type=Path)
    p.add_argument("--offline", action="store_true")
    p.add_argument("--output", type=Path, default=ROOT / "context/chronology.csv")
    a = p.parse_args()
    result = audit(a.audit, a.cache, False, a.offline) + audit(a.audit, a.later, True, a.offline)
    write(a.output, result)
    print("directives", Counter(r["directive"] for r in result))
    print(
        "status", Counter((r["present"], r["bot"], r["same_body"], r["same_created"]) for r in result)
    )
