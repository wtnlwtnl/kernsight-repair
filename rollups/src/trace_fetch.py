"""Cache two Rust master timelines once. Analysis later keeps only audit windows."""

from __future__ import annotations

import argparse
import gzip
import json
import time
from pathlib import Path

import requests

from net import digest, put, stamp, store
from perf import METRIC, X86

URL = "https://perf.rust-lang.org/perf/graphs"


def fetch(root, threads, offline=False):
    params = dict(
        stat=METRIC,
        kind="raw",
        start="2026-07-01",
        end="2026-12-20",
        target=X86,
        backend="llvm",
        frontend_threads=str(threads),
    )
    path = root / f"history/{threads}.json.gz"
    meta = path.with_suffix(".meta")
    if not (path.is_file() and meta.is_file()):
        if offline:
            raise FileNotFoundError(path)
        r = requests.get(
            URL,
            params=params,
            timeout=(20, 120),
            allow_redirects=False,
            headers={"User-Agent": "kernsight-rollups/1.0"},
        )
        r.raise_for_status()
        data = r.content
        check_json = json.loads(data)
        if not check_json.get("commits") or not check_json.get("benchmarks"):
            raise ValueError("empty series")
        store(path, gzip.compress(data, mtime=0))
        put(meta, dict(url=URL, params=params, fetched=stamp(), sha256=digest(data)))
    body = gzip.decompress(path.read_bytes())
    info = json.loads(meta.read_text())
    if info["url"] != URL or info["params"] != params or info["sha256"] != digest(body):
        raise ValueError("timeline integrity check failed")
    return json.loads(body), info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--offline", action="store_true")
    arg = parser.parse_args()
    for k in (1, 4):
        if k == 4 and not arg.offline:
            time.sleep(5)
        data, _ = fetch(arg.cache, k, arg.offline)
        print(
            k,
            len(data["commits"]),
            len(data["benchmarks"]),
            sorted(data["benchmarks"])[:4],
            flush=True,
        )
