"""Independent pre-build roster; graph queries for merge parents and member notifications."""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from collections import Counter
from pathlib import Path

import requests

from github_events import CUTOFF
from net import put, stamp


def events(root):
    frame = json.loads((root / "frame.json").read_bytes())
    prs = {
        p["number"]: p
        for f in sorted((root / "gh/frame").glob("rollup-*.json"))
        for p in json.loads(f.read_bytes())["items"]
    }
    for row in frame:
        body = prs[row["pr"]]["body"].split("Failed merges")[0]
        order = [int(x) for x in re.findall(r"(?m)^[ \t]*-[ \t]+(?:rust-lang/rust)?#(\d+)\b", body)]
        if len(set(order)) != row["size"] or len(order) != row["size"]:
            raise ValueError(f"unexpected successful roster {row['pr']}")
        yield {**row, "members": order}


MERGE = "number mergedAt mergeCommit{oid parents(first:1){nodes{oid}}}"
MEMBER = """number mergedAt changedFiles additions deletions
    files(first:100){totalCount nodes{path additions deletions}}
    comments(last:50){totalCount nodes{databaseId createdAt author{login} body}}"""
EARLY = "number comments(first:100,after:AFTER){totalCount pageInfo{hasNextPage endCursor} nodes{databaseId createdAt author{login} body}}"


def query(session, nums, fields):
    groups = [f"p{n}:pullRequest(number:{n}){{{fields}}}" for n in nums]
    payload = 'query {repository(owner:"rust-lang",name:"rust"){' + "\n".join(groups) + "}}"
    for attempt in range(5):
        time.sleep(1.4 * (2**attempt))
        try:
            r = session.post(
                "https://api.github.com/graphql",
                json={"query": payload},
                timeout=(15, 75),
                allow_redirects=False,
            )
            if r.status_code in (429, 403):
                time.sleep(max(60, int(r.headers.get("retry-after", "0"))))
            r.raise_for_status()
            res = r.json()
            if res.get("errors"):
                raise ValueError(str(res["errors"])[:250])
            return res["data"]["repository"]
        except (requests.RequestException, ValueError) as err:
            print("graphql", attempt, type(err).__name__, str(err)[:180], flush=True)
            if len(nums) > 1 and attempt == 1:
                i = len(nums) // 2
                return query(session, nums[:i], fields) | query(session, nums[i:], fields)
            if attempt == 4:
                raise


def trim_member(session, entry):
    comments = entry.pop("comments")
    nodes = comments["nodes"]
    if comments["totalCount"] > len(nodes):
        nodes = []
        cursor = None
        while True:
            rows = query(session, [entry["number"]], EARLY.replace("AFTER", json.dumps(cursor)))
            comments = rows[f"p{entry['number']}"]["comments"]
            nodes.extend(comments["nodes"])
            if not comments["pageInfo"]["hasNextPage"]:
                break
            cursor = comments["pageInfo"]["endCursor"]
    entry["n_comments"] = len(nodes)
    entry["notifications"] = []
    for c in nodes:
        if (c["author"] or {}).get("login") != "rust-timer" or c["createdAt"] >= CUTOFF:
            continue
        entry["notifications"].append({k: c[k] for k in ["databaseId", "createdAt", "body"]})
    return entry


def collect(root):
    token = os.getenv("GH_TOKEN") or os.environ["GITHUB_TOKEN"]
    session = requests.Session()
    session.headers.update(
        {"Authorization": "Bearer " + token, "User-Agent": "kernsight-rollups/1.0"}
    )
    rows = list(events(root))
    keys = [n for row in rows for n in row["members"]]
    print("members", len(keys), len(set(keys)), "repeats", sum(v > 1 for v in Counter(keys).values()))
    for section, ids, step, fields in [
        ("merge", [row["pr"] for row in rows], 20, MERGE),
        ("members", list(dict.fromkeys(keys)), 10, MEMBER),
    ]:
        path = root / section
        todo = [n for n in ids if not (path / f"{n}.json").exists()]
        for start in range(0, len(todo), step):
            batch = todo[start : start + step]
            result = query(session, batch, fields)
            for n in batch:
                entry = result.get(f"p{n}")
                if not entry or entry["number"] != n:
                    raise ValueError(f"missing {n}")
                if section == "members":
                    entry = trim_member(session, entry)
                put(path / f"{n}.json", {**entry, "fetched": stamp()})
            if start % 50 == 0:
                print(section, start + len(batch), "/", len(todo), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    collect(p.parse_args().cache)
