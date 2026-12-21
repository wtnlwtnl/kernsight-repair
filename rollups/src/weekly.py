"""Public perf triage reports. Source lines are indexed, never republished."""

from __future__ import annotations

import argparse
import re
import time
from pathlib import Path

import requests

from net import digest, put, stamp, store
from records import ROOT, check, rows
from score import write

REV = "ee091931ffa5a28947ea277053ad1545aaadad9e"
REPORTS = """08-03 08-09 08-18 08-23 08-31 09-07 09-14 09-24 09-29 10-05
10-11 10-19 10-26 11-02 11-08 11-15 11-23 11-30 12-07 12-13""".split()
TAG = re.compile(r"^Merged as part of rollup \[#(\d+)\]")
ENTRY = re.compile(r"\[#(\d+)\]\(https://github.com/rust-lang/rust/(?:pull|issues)/\1\)")
LABEL = re.compile(r"^####\s+(Regressions|Improvements|Mixed)\s*$", re.I)


def collect(root, offline=False):
    for date in REPORTS:
        key = f"triage/2026/2026-{date}.md"
        url = f"https://raw.githubusercontent.com/rust-lang/rustc-perf/{REV}/{key}"
        path = root / key
        meta = path.with_suffix(".meta")
        if (not path.exists() or not meta.exists()) and not offline:
            time.sleep(1)
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            store(path, response.content)
            put(meta, dict(url=url, sha256=digest(response.content), fetched=stamp()))
        if not path.is_file() or not meta.is_file():
            raise FileNotFoundError(key)
        yield date, path


def entries(root, members, offline):
    import json

    for date, path in collect(root, offline):
        source = json.loads(path.with_suffix(".meta").read_bytes())
        check(digest(path.read_bytes()) == source["sha256"], "report hash")
        text = path.read_text().splitlines()
        group = None
        for lineno, line in enumerate(text, 1):
            tag = LABEL.search(line)
            if tag:
                group = tag[1].lower()
            roll = TAG.search(line)
            if not roll:
                continue
            event = int(roll[1])
            if event not in members:
                continue
            prev = next(t for t in reversed(text[: lineno - 1]) if t.strip())
            ids = ENTRY.findall(prev)
            observed = set(map(int, ids)) & members[event]
            if not len(observed) == 1 or not group:
                raise ValueError(f"inspect report {date} line {lineno}, {ids}, {group}")
            yield dict(
                event=event,
                member=observed.pop(),
                report=f"2026-{date}",
                line=lineno,
                group=group,
                rev=REV,
                report_sha256=source["sha256"],
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--archive", type=Path, default=ROOT / "archive")
    parser.add_argument("--output", type=Path, default=ROOT / "context")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    members = {}
    for r in rows(args.archive / "members.csv"):
        members.setdefault(int(r["event"]), set()).add(int(r["member"]))
    events = list(entries(args.cache, members, args.offline))
    write(args.output / "weekly.csv", events)
    print(len(events), len(set(r["event"] for r in events)), len(set(r["member"] for r in events)))
