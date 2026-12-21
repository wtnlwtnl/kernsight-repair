"""Collect merged Rust PRs and conversations. No messages are posted."""

from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

from net import Cache, put

FIRST = dt.date(2026, 8, 1)
LAST = dt.date(2026, 12, 13)
CUTOFF = "2026-12-21T00:00:00Z"
TITLE = re.compile(r"^rollup of (\d+)\b.*?pull requests?\b", re.I)
RUST = "repos/rust-lang/rust"


def search(client, term="rollup", first=FIRST, last=LAST):
    out = {}
    start = first
    while start <= last:
        end = min(start + dt.timedelta(days=13), last)
        query = f"repo:rust-lang/rust is:pr is:merged in:title {term} merged:{start}..{end}"
        label = re.sub("[^a-z]+", "", term)
        row = client.gh(
            f"frame/{label}-{start}",
            "search/issues",
            q=query,
            per_page=100,
            sort="created",
            order="asc",
        )
        if row["incomplete_results"] or row["total_count"] != len(row["items"]):
            raise ValueError(f"truncated search, split {start}..{end}")
        for pr in row["items"]:
            num = pr["number"]
            date = pr["pull_request"]["merged_at"]
            if num in out or not str(start) <= date[:10] <= str(end):
                raise ValueError("search duplicate or outside window")
            out[num] = pr
        start = end + dt.timedelta(days=1)
    return out


def collect(client, first=FIRST, last=LAST):
    primary = search(client, "rollup", first, last)
    check = search(client, '"pull requests"', first, last)
    extra = set(check).difference(primary)
    print("title search", len(primary), "cross-check", len(check), "extra", len(extra), flush=True)
    frame = []
    for num, row in sorted((primary | check).items()):
        m = TITLE.search(row["title"].strip())
        if not m:
            print("excluded", num, row["title"][:100], flush=True)
            continue
        frame.append(dict(pr=num, merged=row["pull_request"]["merged_at"], size=int(m[1])))
    frame.sort(key=lambda r: r["merged"])
    print("eligible", len(frame), flush=True)
    put(client.root / "frame.json", frame)
    for i, r in enumerate(frame):
        n = r["pr"]
        posts = client.pages(f"comments/{n}", f"{RUST}/issues/{n}/comments")
        if i % 10 == 0:
            print(f"{i + 1}/{len(frame)}: {n}, {len(posts)} comments", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("--offline", action="store_true")
    args = p.parse_args()
    collect(Cache(args.cache, offline=args.offline, pause=1.06))
