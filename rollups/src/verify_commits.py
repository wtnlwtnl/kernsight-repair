"""Cross-check unrolled Git objects and recover path counts for large PRs."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import requests

from net import put, stamp
from panel import audit
from rosters import query


def unrolled(session, shas):
    clauses = [
        "k"
        + sha
        + ':object(oid:"'
        + sha
        + '"){ ... on Commit {oid parents(first:2){totalCount nodes{oid}} '
        "messageHeadline additions deletions changedFilesIfAvailable}}"
        for sha in shas
    ]
    q = 'query {repository(owner:"rust-lang", name:"rust") {' + "\n".join(clauses) + "}}"
    for attempt in range(5):
        time.sleep(1.8 * 2**attempt)
        try:
            r = session.post(
                "https://api.github.com/graphql",
                json={"query": q},
                timeout=(20, 75),
                allow_redirects=False,
            )
            if r.status_code in (429, 403):
                time.sleep(max(60, int(r.headers.get("retry-after", "0"))))
            r.raise_for_status()
            data = r.json()
            if data.get("errors"):
                raise ValueError(str(data["errors"])[:180])
            return data["data"]["repository"]
        except (requests.RequestException, ValueError) as exc:
            print("commit", attempt, str(exc)[:120], flush=True)
            if attempt == 2 and len(shas) > 1:
                i = len(shas) // 2
                return unrolled(session, shas[:i]) | unrolled(session, shas[i:])
            if attempt == 4:
                raise


def full_files(session, pr):
    cursor = None
    result = []
    while True:
        fields = """files(first:100,after:AFTER){totalCount pageInfo{hasNextPage endCursor}
                 nodes{path additions deletions}}"""
        page = query(session, [pr], fields.replace("AFTER", json.dumps(cursor)))[f"p{pr}"]["files"]
        result.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
    if len(result) != page["totalCount"]:
        raise ValueError(f"missing paths #{pr}")
    return result


def collect(root, *, builds=True, paths=True):
    session = requests.Session()
    token = os.getenv("GH_TOKEN") or os.environ["GITHUB_TOKEN"]
    session.headers.update(
        {"Authorization": "Bearer " + token, "User-Agent": "kernsight-rollups/1.0"}
    )
    rows = list(audit(root, partial=True))
    if builds:
        keys = [m["sha"] for r in rows for m in r["members"] if m["sha"]]
        path = root / "objects"
        todo = sorted(set(k for k in keys if not (path / f"{k}.json").exists()))
        for start in range(0, len(todo), 12):
            block = todo[start : start + 12]
            data = unrolled(session, block)
            for sha in block:
                obj = data["k" + sha]
                if not obj:
                    print("absent", sha)
                    continue
                if obj["oid"] != sha:
                    raise ValueError("unexpected Git object")
                put(path / f"{sha}.json", {**obj, "fetched": stamp()})
            if start % 120 == 0:
                print("objects", start + len(block), "/", len(todo), flush=True)
    if paths:
        for path in sorted((root / "members").glob("*.json")):
            info = json.loads(path.read_bytes())
            out = root / "paths" / path.name
            if len(info["files"]["nodes"]) < info["changedFiles"] and not out.exists():
                files = full_files(session, info["number"])
                print(info["number"], len(files), flush=True)
                put(out, files)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("--paths-only", action="store_true")
    args = p.parse_args()
    collect(args.cache, builds=not args.paths_only)
