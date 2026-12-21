"""Index public triage-label comments and explicit revert references by PR number."""

from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

from github_events import CUTOFF, FIRST, RUST
from net import Cache
from records import ARCHIVE, ROOT, check, rows
from score import write

REVERT_END = dt.date(2026, 12, 20)
CLOSE = re.compile(r"(?im)^\s*@rustbot\s+label:?\s+[^\n]*\+perf-regression-triaged\b")
LINK = re.compile(
    r"(?i)(?:https://github.com/rust-lang/rust/(?:pull|issues)/|(?<![\w/])(?:rust-lang/rust)?#)(\d+)\b"
)
EXPLICIT = re.compile(
    r"(?i)\b(?:revert(?:s|ing|ed)?|back(?:s|ed)? out)\s+(?:PR\s+)?(?:https://github.com/rust-lang/rust/(?:pull|issues)/|(?:rust-lang/rust)?#)(\d+)\b|rollup merge of #(\d+)\b"
)


def labels(client, events, members):
    for n, e in events.items():
        posts = client.pages(f"comments/{n}", f"{RUST}/issues/{n}/comments")
        for p in posts:
            if not e["merged"] <= p["created_at"] < CUTOFF:
                continue
            user = p["user"]
            if user["type"] == "Bot" or user["login"] in {"rust-timer", "rustbot", "bors"}:
                continue
            body = p["body"] or ""
            if not CLOSE.search(body):
                continue
            links = sorted(set(map(int, LINK.findall(body))) & members[n])
            yield dict(
                event=n,
                comment=p["id"],
                created=p["created_at"],
                updated=p["updated_at"],
                noise_word=int(bool(re.search(r"(?i)\bnoise\b", body))),
                rust_timer_word=int("rust-timer" in body.lower()),
                explicit_members=" ".join(map(str, links)),
            )


def reverts(client, events, members):
    mapping = {n: e for e, items in members.items() for n in items}
    check(len(mapping) == sum(map(len, members.values())), "reused member")
    start = FIRST
    seen = set()
    while start <= REVERT_END:
        end = min(start + dt.timedelta(days=29), REVERT_END)
        query = f"repo:rust-lang/rust is:pr is:merged in:title revert merged:{start}..{end}"
        data = client.gh(
            f"reverts/{start}", "search/issues", q=query, per_page=100, sort="created", order="asc"
        )
        check(
            not data["incomplete_results"] and data["total_count"] == len(data["items"]), "truncation"
        )
        for r in data["items"]:
            number = r["number"]
            check(number not in seen, "repeated revert")
            seen.add(number)
            date = r["pull_request"]["merged_at"]
            text = r["title"] + "\n" + (r["body"] or "")
            links = sorted(set(map(int, LINK.findall(text))) & mapping.keys())
            direct = {int(a or b) for a, b in EXPLICIT.findall(text)}
            for pr in links:
                event = mapping[pr]
                if date <= events[event]["merged"]:
                    continue
                yield dict(
                    event=event,
                    member=pr,
                    revert_candidate=number,
                    subsequent_rollup=mapping.get(number),
                    merged=date,
                    explicit=int(pr in direct),
                )
        start = end + dt.timedelta(days=1)
    print("merged title search", len(seen))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("--archive", type=Path, default=ARCHIVE)
    p.add_argument("--output", type=Path, default=ROOT / "context")
    p.add_argument("--offline", action="store_true")
    args = p.parse_args()
    client = Cache(args.cache, offline=args.offline, pause=2.2)
    frame = {int(r["event"]): r for r in rows(args.archive / "events.csv")}
    cohort = {n: set() for n in frame}
    for r in rows(args.archive / "members.csv"):
        cohort[int(r["event"])].add(int(r["member"]))
    closed = list(labels(client, frame, cohort))
    changes = list(reverts(client, frame, cohort))
    write(args.output / "labels.csv", closed)
    write(args.output / "revert_candidates.csv", changes)
    print("comments", len(closed), "revert links", len(changes))
