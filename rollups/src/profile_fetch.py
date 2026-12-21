"""Collect the 27 prespecified helloworld self-profiles. See abi/SERVICE.md."""

from __future__ import annotations

import argparse
import gzip
import json
import time
from pathlib import Path

import msgpack
import requests

from local import variants
from net import digest, put, stamp, store
from records import ARCHIVE, X86, check

URL = "https://perf.rust-lang.org/perf/self-profile"
QUERIES = {"raw": "fn_abi_of_instance_raw", "basic": "fn_abi_of_instance_no_deduced_attrs"}


def fetch(index, client, query, offline):
    target, info = index.with_suffix(".bin"), index.with_suffix(".json")
    if not target.exists() or not info.exists():
        check(not offline, "missing profile")
        time.sleep(max(0, getattr(client, "next_request", 0) - time.monotonic()))
        r = client.post(URL, json=query, timeout=(15, 60), allow_redirects=False)
        if r.status_code not in (200, 500):
            r.raise_for_status()
            raise ValueError("unexpected status")
        store(target, r.content)
        put(
            info,
            dict(
                endpoint=URL,
                query=query,
                fetched=stamp(),
                status=r.status_code,
                sha256=digest(r.content),
            ),
        )
        client.next_request = time.monotonic() + 11
    data, meta = target.read_bytes(), json.loads(info.read_bytes())
    check(
        meta["endpoint"] == URL and meta["query"] == query and meta["sha256"] == digest(data),
        "profile key",
    )
    return data, meta


def extract(data, meta):
    info = {k: meta[k] for k in ("fetched", "sha256", "status")}
    if meta["status"] == 500:
        msg = data.decode().strip()
        check(
            msg.startswith(
                (
                    "No self-profile data was found.",
                    "could not find artifact ",
                    "Cannot find self-profile data",
                )
            ),
            msg[:180],
        )
        return info | dict(labels=None, counts=None)
    check(meta["status"] == 200, "bad status")
    record = msgpack.unpackb(data, strict_map_key=True)
    check(record["base_profile_delta"] is None, "unexpected delta")
    labels = record["profile"]["query_data"]
    entries = {r["label"]: r for r in labels}
    check(len(entries) == len(labels) > 0, "empty or repeated labels")
    counts = {}
    for k, name in QUERIES.items():
        q = entries.get(name)
        counts[k] = (
            None
            if q is None
            else dict(
                misses=q["number_of_cache_misses"],
                hits=q["number_of_cache_hits"],
                calls=q["invocation_count"],
            )
        )
    return info | dict(labels=len(labels), counts=counts)


def collect(cache, offline):
    client = requests.Session()
    client.headers.update({"User-Agent": "kernsight-repair-rollup-study/1.0"})
    versions = variants(ARCHIVE)["abi"]
    pairs = ("base", "original")
    profiles = ("debug", "opt", "check")
    order = [(p, v) for p in profiles for v in pairs]
    order.extend((p, v) for p in profiles for v in versions if v not in pairs)
    rows = []
    for i, (p, v) in enumerate(order):
        if i == 6 and all(r["status"] != 200 for r in rows):
            break
        query = dict(
            commit=versions[v],
            base_commit=None,
            benchmark="helloworld",
            profile=p,
            scenario="full",
            target=X86,
            backend="llvm",
            frontend_threads="1",
        )
        data, meta = fetch(cache / (p + "-" + v), client, query, offline)
        row = dict(variant=v, query=query, **extract(data, meta))
        print(row["fetched"], p, v, row["status"], row["counts"], flush=True)
        rows.append(row)
    return dict(endpoint=URL, queries=QUERIES, profiles=rows)


def payload(cache, study):
    bodies = []
    for item in study["profiles"]:
        stem = item["query"]["profile"] + "-" + item["variant"]
        data = (cache / (stem + ".bin")).read_bytes()
        check(digest(data) == item["sha256"], "profile changed")
        bodies.append(data)
    return gzip.compress(msgpack.packb(bodies, use_bin_type=True), mtime=0)


def verify(responses, study):
    raw = msgpack.unpackb(gzip.decompress(responses))
    for data, rec in zip(raw, study["profiles"], strict=True):
        check(digest(data) == rec["sha256"], "profile digest")
        check(
            extract(data, rec) | dict(variant=rec["variant"], query=rec["query"]) == rec,
            "extracted counts",
        )
        if rec["status"] == 500:
            check(rec["query"]["commit"].encode() in data, "artifact missing for wrong commit")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cache", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--responses", type=Path)
    a = ap.parse_args()
    study = collect(a.cache, a.offline)
    if a.responses:
        raw = payload(a.cache, study)
        verify(raw, study)
        store(a.responses, raw)
    put(a.output, study)
