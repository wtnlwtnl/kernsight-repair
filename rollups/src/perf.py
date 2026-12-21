"""Fetch read-only Rust performance comparisons keyed by two immutable commits."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import msgpack
import requests

from net import Cache, put, stamp
from rosters import events

SHA = re.compile("[0-9a-f]{40}")
METRIC = "instructions:u"
X86 = "x86_64-unknown-linux-gnu"
ARM = "aarch64-unknown-linux-gnu"
DIMS = ("benchmark", "profile", "scenario", "target", "backend", "frontend_threads")


def read_merge(root, row):
    info = json.loads((root / f"merge/{row['pr']}.json").read_bytes())
    if row["merged"] != info["mergedAt"]:
        raise ValueError(f"merge time disagrees {row['pr']}")
    merge = info["mergeCommit"]
    return merge["parents"]["nodes"][0]["oid"], merge["oid"]


def path_key(base, end, metric=METRIC):
    if not SHA.fullmatch(base) or not SHA.fullmatch(end) or not re.fullmatch("[a-z:-]+", metric):
        raise ValueError("bad performance comparison key")
    return f"perf/{metric.replace(':', '-')}/{base}-{end}.mpack"


def comparison(client, base, end, metric=METRIC):
    payload = {"start": base, "end": end, "stat": metric}
    key = path_key(base, end, metric)
    raw, meta = client.request(key, perf=payload)
    data = msgpack.unpackb(raw, strict_map_key=True)
    if data["a"]["commit"] != base or data["b"]["commit"] != end:
        raise ValueError("unexpected performance result versions")
    return data, meta


def collect(client, tasks, metric=METRIC):
    errors = 0
    for i, (pr, member, base, end) in enumerate(tasks, 1):
        try:
            data, _ = comparison(client, base, end, metric)
        except (requests.RequestException, ValueError, KeyError, RuntimeError) as err:
            errors += 1
            print("failure", pr, member, type(err).__name__, str(err)[:160], flush=True)
            put(
                client.root / "errors" / (path_key(base, end, metric) + ".json"),
                {"fetched": stamp(), "reason": str(err)[:160]},
            )
            if errors >= 6:
                raise RuntimeError("too many consecutive failures") from err
            continue
        errors = 0
        if not data["is_contiguous"] or data["b"]["pr"] != member:
            print("check parent/PR", pr, member, data["b"]["pr"], data["is_contiguous"])
        if i == 1 or i % 20 == 0 or i == len(tasks):
            print(f"{i}/{len(tasks)}", pr, member, len(data["compile_comparisons"]), flush=True)


def merge_tasks(root):
    return [(r["pr"], r["pr"], *read_merge(root, r)) for r in events(root)]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("--members", action="store_true")
    p.add_argument("--metric", default=METRIC)
    p.add_argument("--offline", action="store_true")
    args = p.parse_args()
    if args.members:
        from panel import member_tasks

        tasks = member_tasks(args.cache)
    else:
        tasks = merge_tasks(args.cache)
    collect(Cache(args.cache, offline=args.offline, pause=1.8), tasks, args.metric)
