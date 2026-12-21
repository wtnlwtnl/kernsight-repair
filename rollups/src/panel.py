"""Join explicit lists of successful rollup members to bot evidence and API data."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from github_events import CUTOFF
from net import Cache
from perf import read_merge
from rosters import events

HEX = r"[a-f0-9]{40}"
PARENT = re.compile(
    r"\*(?:parent commit|previous master)\*:\s*\[[^\]]*\]\(https://github.com/rust-lang/rust/commit/("
    + HEX
    + r")\)",
    re.I,
)
BUILD = re.compile(r"^\|\s*#(\d+)\s*\|([^\n]*)", re.M)
SHA_CELL = re.compile(r"\|`(" + HEX + r")`")
LINK = re.compile(
    r"https://perf\.rust-lang\.org/compare\.html\?start=("
    + HEX
    + r")&end=("
    + HEX
    + r")&stat=instructions:u"
)
TRIED = re.compile(r"<!-- rust-timer:triage-body-start-pr-(\d+) -->")
BOT = {"rust-bors[bot]", "rust-timer"}


def parse_table(body):
    parent = PARENT.search(body)
    builds = {}
    for pr, rest in BUILD.findall(body):
        version = SHA_CELL.search(rest)
        if int(pr) in builds:
            raise ValueError("duplicate member in table")
        builds[int(pr)] = version[1] if version else None
    return (parent[1] if parent else None), builds


def parse_status(body):
    txt = re.search(r"### Overall result: ([^\n]+)", body)
    if not txt:
        return "unknown"
    tag = txt[1]
    if "regressions and improvements" in tag:
        return "mixed"
    if "regressions" in tag:
        return "regression"
    if "improvements" in tag:
        return "improvement"
    if "no relevant changes" in tag:
        return "neutral"
    return "unknown"


def comment_post(p):
    return {"id": p["id"], "created": p["created_at"], "updated": p["updated_at"]}


def inspect(row, parent, whole, posts, member_data):
    """All choices use identifiers, timestamps and availability, never test outcomes."""
    pr = row["pr"]
    order = row["members"]
    catalog = defaultdict(list)
    tables = []
    links = defaultdict(list)
    triages, receipts = [], []
    requested = set()
    whole_status = "unknown"
    aggregate = None
    for p in sorted(posts, key=lambda x: (x["created_at"], x["id"])):
        if p["created_at"] >= CUTOFF:
            continue
        b = p["body"] or ""
        actor = p["user"]["login"]
        if actor not in BOT:
            if re.search(r"(?im)^\s*@rust-timer\s+(?:triage|build)\b", b):
                receipts.append(p["id"])
            continue
        if "Perf builds for each rolled up PR" in b:
            base, builds = parse_table(b)
            report = dict(
                **comment_post(p),
                same_base=base == parent,
                same_members=set(builds) == set(order),
                n_built=sum(s is not None for s in builds.values()),
            )
            tables.append(report)
            if report["same_base"] and report["same_members"]:
                for n, sha in builds.items():
                    if sha:
                        catalog[n].append((p["id"], sha))
        if actor != "rust-timer":
            continue
        starts = set(map(int, TRIED.findall(b)))
        if starts:
            triages.append(dict(**comment_post(p), requested=len(starts)))
            requested.update(starts)
        for source, end in LINK.findall(b):
            if source == parent:
                links[end].append((p["created_at"], pr, p["id"]))
                if end == whole and aggregate is None:
                    aggregate = comment_post(p)
                    whole_status = parse_status(b)
    members = []
    for n in order:
        notice = member_data.get(n)
        if notice:
            for notification in notice["notifications"]:
                if notification["createdAt"] >= CUTOFF:
                    continue
                for start, finish in LINK.findall(notification["body"]):
                    if start == parent:
                        links[finish].append(
                            (notification["createdAt"], n, notification["databaseId"])
                        )
        available = list(dict.fromkeys(v for _, v in catalog[n]))
        linked = [s for s in available if links.get(s)]
        # Earliest table with a comparison, otherwise earliest successful listing.
        end = (linked or available or [None])[0]
        link = min(links.get(end, ()), default=None)
        members.append(
            {
                "pr": n,
                "sha": end,
                "requested": n in requested,
                "n_builds": len(available),
                "table": next((i for i, s in catalog[n] if s == end), None),
                "result": dict(zip(["created", "pr", "id"], link)) if link else None,
            }
        )
    return dict(
        row,
        base=parent,
        sha=whole,
        status=whole_status,
        whole=aggregate,
        tables=tables,
        triages=triages,
        commands=receipts,
        members=members,
    )


def audit(root: Path, *, partial=False):
    client = Cache(root, offline=True)
    for row in events(root):
        pr = row["pr"]
        try:
            posts = client.pages(f"comments/{pr}", f"repos/rust-lang/rust/issues/{pr}/comments")
        except FileNotFoundError:
            if partial:
                continue
            raise
        members = {}
        for m in row["members"]:
            path = root / f"members/{m}.json"
            if partial and not path.exists():
                continue
            members[m] = json.loads(path.read_bytes())
        yield inspect(row, *read_merge(root, row), posts, members)


def member_tasks(root, *, partial=False):
    return [
        (r["pr"], m["pr"], r["base"], m["sha"])
        for r in audit(root, partial=partial)
        for m in r["members"]
        if m["result"] or (m["sha"] and m["requested"])
    ]


def overview(rows):
    print("events", len(rows), "members", sum(r["size"] for r in rows))
    print("bot", Counter(r["status"] for r in rows))
    print("formats", Counter(len(r["tables"]) for r in rows))
    print("builds", Counter(m["n_builds"] for r in rows for m in r["members"]))
    print("tables", Counter((t["same_base"], t["same_members"]) for r in rows for t in r["tables"]))
    print("triage counts", Counter(len(r["triages"]) for r in rows))
    print("commands", Counter(len(r["commands"]) for r in rows))
    for name, fn in [("tried", lambda m: m["requested"]), ("linked", lambda m: bool(m["result"]))]:
        pairs = [(r["size"], sum(map(fn, r["members"]))) for r in rows]
        print(
            name,
            sum(b for a, b in pairs),
            Counter("all" if a == b else "some" if b else "none" for a, b in pairs),
        )


if __name__ == "__main__":
    import sys

    overview(list(audit(Path(sys.argv[1]), partial="--partial" in sys.argv)))
