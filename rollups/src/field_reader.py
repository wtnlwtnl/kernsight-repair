"""Operational check of the binary reader on the one additional UTC day in DEPLOYMENT.md."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from github_events import TITLE, search
from net import Cache, digest, put, stamp
from perf import METRIC
from records import check
from rust_reader import ReaderError, decode, read_rollup

DAY = date(2026, 12, 21)
PERF = "https://perf.rust-lang.org/perf/get"


def details(client, pr, size):
    # Only the private cache contains raw responses. Record requests in
    # order, including a failure before the reader can produce any state.
    calls = []
    replies = {}
    phase = "decision"

    def read(url, payload=None):
        tag = digest(json.dumps([url, payload], sort_keys=True).encode())
        if tag in replies:
            return replies[tag]
        req = {"url": url, "payload": payload, "phase": phase}
        calls.append(req)
        path = "reader/" + tag
        error = client.root / (path + ".error")
        if error.is_file():
            req.update(json.loads(error.read_bytes()))
            raise OSError("unavailable comparison or thread")
        try:
            if payload:
                check(url == PERF, "wrong perf endpoint")
                raw, meta = client.request(path, perf=payload)
            else:
                check(
                    url.startswith("https://api.github.com/repos/rust-lang/rust/"),
                    "read-only Rust endpoint",
                )
                parsed = urlsplit(url)
                raw, meta = client.request(
                    path, github=parsed.path.lstrip("/"), params=dict(parse_qsl(parsed.query))
                )
        except (OSError, RuntimeError) as exc:
            if isinstance(exc, FileNotFoundError):
                raise
            failed = dict(
                fetched=stamp(),
                error=type(exc).__name__,
                http=getattr(getattr(exc, "response", None), "status_code", None),
            )
            req.update(failed)
            if not client.offline:
                put(error, failed)
            raise OSError("unavailable comparison or thread") from exc
        check(len(raw) <= 12_000_000, "reply too large")
        req.update(bytes=len(raw), fetched=meta["fetched"], sha256=meta["sha256"])
        replies[tag] = raw
        return raw

    record = dict(event=pr, size=size, requests=calls)
    try:
        data = read_rollup(pr, read, budget=size)
    except ReaderError as exc:
        known = {
            "no flagged increase on this architecture": "no_increase",
            "need one unambiguous complete unrolled-build table": "no_table",
            "incomplete thread": "inconsistent_thread",
            "unavailable comparison or thread": "unavailable",
            "no x86-64 measurements": "no_measurements",
        }
        return dict(**record, status=known.get(str(exc), "unusable"), error=type(exc).__name__)
    check(len(data["headers"]) == size, "search and roster size differ")
    record["read"] = data
    if not data["advice"]["stop"]:
        return dict(**record, status="blocked")
    # The actual decision is now fixed. Reuse any recorded comparison
    # exactly as seen and only now request outstanding measurements.
    phase = "audit"

    def compare(n, sha):
        return decode(
            read(PERF, dict(start=data["base"], end=sha, stat=METRIC)), n, data["base"], sha, n == pr
        )

    targets = {k: v for k, v in compare(pr, data["merge"]).items() if v[2]}
    record["targets"] = {k: v[:2] for k, v in targets.items()}
    audit = []
    for header in data["headers"]:
        n, sha = header["member"], header["version"]
        try:
            observed = compare(n, sha)
        except ReaderError:
            observed = {}
        matches = []
        unknown = []
        for k, v in sorted(targets.items()):
            if k not in observed or observed[k][:2] != v[:2]:
                unknown.append(k)
            elif observed[k][2]:
                matches.append(k)
        audit.append(dict(member=n, version=sha, matches=matches, unknown=unknown))
    return dict(**record, status="decided", audit=audit)


def run(client, *, titles=False):
    frame = {}
    searches = []
    for term in ("rollup", '"pull requests"'):
        result = search(client, term, DAY, DAY)
        label = "rollup" if term == "rollup" else "pullrequests"
        meta = json.loads((client.root / f"gh/frame/{label}-{DAY}.json.meta").read_bytes())
        searches.append(
            dict(term=term, ids=sorted(result), fetched=meta["fetched"], sha256=meta["sha256"])
        )
        if titles:
            searches[-1]["rollups"] = sorted(
                n for n, p in result.items() if TITLE.search(p["title"].strip())
            )
        for n, pr in result.items():
            m = TITLE.search(pr["title"].strip())
            if not m:
                continue
            info = (int(m[1]), pr["pull_request"]["merged_at"])
            check(frame.setdefault(n, info) == info, "inconsistent search responses")
    if titles:
        return dict(day=str(DAY), searches=searches)
    events = []
    for pr, (size, merged) in sorted(frame.items(), key=lambda item: item[1][1]):
        result = details(client, pr, size)
        events.append(dict(merged=merged, **result))
        print(pr, merged, result["status"], len(result["requests"]), flush=True)
    return dict(day=str(DAY), searches=searches, events=events)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("output", type=Path, help="new file for inspection before release")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--titles", action="store_true", help="repeat only the two title searches")
    a = p.parse_args()
    if a.output.exists() or (not a.offline and stamp()[:10] <= str(DAY)):
        p.error("use an unused output path after the end of the specified UTC day")
    if a.titles and not a.offline and stamp() < "2026-12-22T06:00:00Z":
        p.error("the second title search belongs after 06:00 UTC")
    put(a.output, run(Cache(a.cache, offline=a.offline, pause=2.0), titles=a.titles))
