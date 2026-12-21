"""Optional rate-limited availability audit on rustc-perf's public comparison endpoint."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import msgpack
import requests

from net import digest, put, stamp, store
from notice_sample import selections, verify
from records import DIMS, Reader, check
from release import status
from score import write

URL = "https://perf.rust-lang.org/perf/get"


def fetch(folder, task, client, offline):
    key = task["kind"] + "-" + str(task["event"])
    payload = dict(start=task["base"], end=task["version"], stat="instructions:u")
    target = folder / (key + ".bin")
    info = folder / (key + ".json")
    if not (target.is_file() and info.is_file()):
        check(not offline, "missing response " + key)
        r = client.post(URL, json=payload, timeout=(15, 60), allow_redirects=False)
        if r.status_code not in (200, 500):
            r.raise_for_status()
            raise ValueError("unexpected response")
        if r.status_code == 500 and not r.text.startswith("could not find end commit for bound"):
            r.raise_for_status()
        store(target, r.content)
        put(
            info,
            dict(
                url=URL, body=payload, code=r.status_code, sha256=digest(r.content), fetched=stamp()
            ),
        )
        client.next_request = time.monotonic() + 10
    raw = target.read_bytes()
    meta = json.loads(info.read_bytes())
    check(
        digest(raw) == meta["sha256"] and meta["body"] == payload and meta["url"] == URL,
        "cached response",
    )
    return raw, {k: meta[k] for k in ("code", "sha256", "fetched")}


def collect(folder, offline):
    client = requests.Session()
    client.headers.update({"User-Agent": "kernsight-repair-rollup-study/1.0"})
    events = {
        e.pr: e for e in Reader().cohort() if e.flags() and len(e.common(e.flags())) != len(e.flags())
    }
    for task in selections():
        if not (folder / (task["kind"] + "-" + str(task["event"]) + ".json")).exists():
            time.sleep(max(0, getattr(client, "next_request", 0) - time.monotonic()))
        raw, meta = fetch(folder, task, client, offline)
        r = dict(**task, **meta, status=None, message="", cells=None, shared=None, matches=None)
        if meta["code"] == 500:
            msg = raw.decode("utf8").strip()
            check(
                msg.startswith("could not find end commit for bound")
                and task["version"] in msg
                and len(msg) < 128,
                "unresolved bound",
            )
            r.update(status="absent", message=msg)
        else:
            data = msgpack.unpackb(raw, strict_map_key=True)
            check(
                data["a"]["commit"] == task["base"] and data["b"]["commit"] == task["version"],
                "wrong pair",
            )
            msg = status(task["event"], {"verified_parent_and_title": True}, task["member"], data)
            r.update(
                status="present" if msg == "ok" else "excluded",
                message=msg,
                cells=len(data["compile_comparisons"]),
            )
            if msg == "ok":
                e = events[task["event"]]
                lookup = {
                    tuple(str(x[k]) for k in DIMS): x["comparison"]
                    for x in data["compile_comparisons"]
                }
                hits = []
                for cell in e.flags():
                    c = lookup.get(tuple(e.cells[cell][k] for k in DIMS))
                    if c and c["statistics"][0] == e.whole[cell].a:
                        hits.append(bool(c["is_relevant"] and c["statistics"][1] > e.whole[cell].a))
                r.update(shared=len(hits), matches=sum(hits))
        if task["kind"] != "lookup":
            check(r["status"] == "present", "positive control failed")
        print(task["kind"], task["event"], r["status"], r["cells"], flush=True)
        yield r


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--offline", action="store_true")
    args = p.parse_args()
    data = list(collect(args.folder, args.offline))
    write(args.output, data)
    verify(args.output)
