"""Recollect immediate Git trees for tests-only unrolled builds and first parents."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import time
from pathlib import Path

from records import ROOT, Reader, check, member

EXPORT = ROOT / "context/roots.json.gz"


def controls(reader):
    for n, roster in reader.members.items():
        for m, data in roster.items():
            pr = member(data)
            if (
                pr.tests_only
                and pr.same_diffstat
                and reader.variants.get((n, m), {}).get("status") == "ok"
            ):
                yield n, m, reader.events[n]["base"], data["version"]


def tree_id(entries):
    """Check that the list is complete by reconstructing the Git tree object."""
    names = set()
    records = {}
    for entry in entries:
        name, mode, kind, oid = (entry[k] for k in ("name", "mode", "type", "oid"))
        check(name not in names and name and "/" not in name and "\0" not in name, "bad entry")
        names.add(name)
        check(
            kind in ("tree", "blob", "commit") and (mode == 0o40000) == (kind == "tree"),
            "entry type",
        )
        check(re.fullmatch("[0-9a-f]{40}", oid), "object ID")
        tag = name.encode("utf8") + (b"/" if kind == "tree" else b"")
        records[tag] = f"{mode:o} {name}\0".encode("utf8") + bytes.fromhex(oid)
    raw = b"".join(records[tag] for tag in sorted(records))
    return hashlib.sha1(f"tree {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()


def objects(reader):
    return sorted({sha for _, _, start, end in controls(reader) for sha in (start, end)})


def validate(data, names):
    check(sorted(data) == names, "tree coverage")
    for name, value in data.items():
        check(value["oid"] == name, "wrong version")
        tree = value["tree"]
        check(tree["oid"] == tree_id(tree["entries"]), "incomplete tree listing")


def fetch(client, names):
    queries = []
    for sha in names:
        check(re.fullmatch("[a-f0-9]{40}", sha), "commit")
        queries.append(
            f'k{sha}:object(oid:"{sha}")'
            "{... on Commit {oid tree {oid entries {name mode type oid}}}}"
        )
    query = 'query {repository(owner:"rust-lang", name:"rust") {' + "\n".join(queries) + "}}"
    for attempt in range(4):
        response = client.post(
            "https://api.github.com/graphql",
            json={"query": query},
            timeout=(20, 60),
            allow_redirects=False,
        )
        if response.status_code in (403, 429, 502, 503):
            time.sleep(max(12 * (attempt + 1), int(response.headers.get("retry-after", 0))))
            continue
        response.raise_for_status()
        result = response.json()
        if result.get("errors"):
            raise ValueError(str(result["errors"])[:200])
        return {k[1:]: v for k, v in result["data"]["repository"].items()}
    raise ValueError("GitHub could not serve the request")


def collect(cache, target):
    import requests

    from net import put, store

    root = cache / "reference-trees"
    wanted = objects(Reader())
    client = requests.Session()
    token = os.getenv("GH_TOKEN") or os.environ["GITHUB_TOKEN"]
    client.headers.update(
        {"Authorization": "Bearer " + token, "User-Agent": "KernSight-Repair-rollups/1.0"}
    )
    todo = [name for name in wanted if not (root / name).exists()]
    for i in range(0, len(todo), 15):
        group = todo[i : i + 15]
        values = fetch(client, group)
        validate(values, group)
        for key, obj in values.items():
            put(root / key, obj)
        print(f"Checked {i + len(group)}/{len(todo)} trees", flush=True)
        if i + len(group) < len(todo):
            time.sleep(1.7)
    data = {key: json.loads((root / key).read_bytes()) for key in wanted}
    validate(data, wanted)
    raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    store(target, gzip.compress(raw, compresslevel=9, mtime=0))


def inspect(reader, path=EXPORT):
    data = json.loads(gzip.decompress(path.read_bytes()))
    validate(data, objects(reader))
    for n, m, p, v in controls(reader):
        a, b = (data[tag]["tree"] for tag in (p, v))
        versions = [{r["name"]: r for r in x["entries"]} for x in (a, b)]
        before, after = versions
        diff = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
        known = diff == ["tests"] and all(
            t.get("tests", {}).get("type") == "tree"
            and all(nm in t for nm in ("compiler", "library", "src"))
            for t in versions
        )
        yield dict(
            event=n,
            member=m,
            parent=p,
            version=v,
            parent_tree=a["oid"],
            member_tree=b["oid"],
            changed=" ".join(diff),
            verified=int(known),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, help="retrieve the GitHub trees into a private cache")
    p.add_argument("--output", type=Path, default=EXPORT)
    args = p.parse_args()
    if args.cache:
        collect(args.cache, args.output)
    summary = list(inspect(Reader(), args.output))
    print(sum(row["verified"] for row in summary), "confirmed out of", len(summary))
