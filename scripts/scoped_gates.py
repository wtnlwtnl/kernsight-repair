"""Count the second threshold audit and optionally recheck public source content without running it."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path, PurePosixPath

import requests

FILE = Path(__file__).resolve().parents[1] / "manifests/scoped-gates.json"
COMMIT = re.compile(r"https://github\.com/([a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+)/commit/([a-f0-9]{40})")
QUERIES = (
    'k6 "per-endpoint thresholds"',
    'k6 "group_duration" thresholds',
    'k6 "thresholds" remove',
    'k6 "http_req_duration" relax',
)


def recount(doc):
    expected = [
        f"{k}{i + 1}" for k, n in zip("ABCD", (10, 6, 10, 10), strict=True) for i in range(n)
    ]
    if (
        doc["order"] != "best-match"
        or [r["id"] for r in doc["hits"]] != expected
        or doc["queries"]
        != [q + " is:public committer-date:2025-01-01..2026-10-31" for q in QUERIES]
    ):
        raise ValueError("Different source search")
    labels = Counter()
    names, repos = {}, set()
    files = []
    grouped = set()
    for r in doc["hits"]:
        matched = COMMIT.fullmatch(r["url"])
        if not matched:
            raise ValueError("Unrecognized location")
        repo, sha = matched.groups()
        if sha in names:
            if r.get("same_as") != names[sha] or "code" in r:
                raise ValueError("Duplicate classification")
            continue
        if "same_as" in r or not r["comment"].strip():
            raise ValueError("Missing observation")
        names[sha] = r["id"]
        repos.add(repo.lower())
        label = r["code"]
        labels[label] += 1
        if label in {"Pooled", "Scoped", "Nested"}:
            if "after" not in r:
                raise ValueError("No source record")
            if label in {"Pooled", "Nested"}:
                grouped.add((r["before"]["sha256"], r["after"]["sha256"]))
        for which in ("before", "after"):
            if which not in r:
                continue
            data = r[which]
            path = PurePosixPath(data["path"])
            if (
                path.is_absolute()
                or ".." in path.parts
                or not re.fullmatch("[a-f0-9]{64}", data["sha256"])
            ):
                raise ValueError("Bad source path or fingerprint")
            files.append((r["id"], repo, sha, which, data))
    if (
        len(repos) != 32
        or len(files) != 19
        or len(grouped) != 1
        or labels != {"Pooled": 2, "Scoped": 13, "Other": 18}
    ):
        raise ValueError("Reconcile counts with the text")
    return {
        "commits": len(names),
        "repos": len(repos),
        "counts": dict(labels),
        "pairs": len(grouped),
        "snapshots": len(files),
    }, files


def audit(files):
    for tag, repo, rev, which, data in files:
        if which == "before":
            info = requests.get(f"https://api.github.com/repos/{repo}/commits/{rev}", timeout=30)
            info.raise_for_status()
            rev = info.json()["parents"][0]["sha"]
            if not re.fullmatch("[a-f0-9]{40}", rev):
                raise ValueError("Invalid first parent")
        response = requests.get(
            f"https://raw.githubusercontent.com/{repo}/{rev}/{data['path']}", timeout=35
        )
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != data["sha256"]:
            raise ValueError(f"Source changed for {tag} {which}")
        if tag in ("D8", "D10"):
            text = response.content.decode("utf-8")
            caps = (500, 200) if which == "before" else (2000, 500)
            for metric, limit in zip(
                ("http_req_duration", "health_response_time"), caps, strict=True
            ):
                if not re.search(rf"\b{metric}:\s*\[\s*'p\(95\)<{limit}'", text):
                    raise ValueError(f"Different threshold for {tag} {which}")
            if "healthResponseTime.add(resp.timings.duration)" not in text:
                raise ValueError("Health trend no longer measures response timings")
        print(tag, which, rev, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify-source", action="store_true")
    args = cli.parse_args()
    summary, sources = recount(json.loads(FILE.read_text()))
    if args.verify_source:
        audit(sources)
    print(summary)
