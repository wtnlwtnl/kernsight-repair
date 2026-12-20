"""Recount screened commits and optionally recheck the six numerical changes on GitHub."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import requests

DATA = Path(__file__).resolve().parents[1] / "manifests/gates.json"
URL = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/commit/([a-f0-9]{40})")
QUERIES = (
    '"performance regression threshold"',
    '"benchmark threshold"',
    '"alert-threshold" benchmark',
    '"regressions_thresholds"',
)
LABELS = {"Changed", "Scope", "Other", "Unknown"}
POSITIVE = {"B3", "C7", "C8", "C9", "C10", "D3"}
SWIFT = "Benchmarks/Thresholds/ToASCIIBenchs.To_ASCII_Lax_Multiple_Domains_CPU_300K.p90.json"


def counts(data):
    q = [s + " is:public committer-date:2025-01-01..2026-10-31" for s in QUERIES]
    names = [f"{a}{i}" for a in "ABCD" for i in range(1, 11)]
    if (
        data["queries"] != q
        or data["order"] != "best-match"
        or names != [r["id"] for r in data["hits"]]
    ):
        raise ValueError("Different selection")
    seen = {}
    totals = Counter()
    changes = {}
    for row in data["hits"]:
        match = URL.fullmatch(row["url"])
        if not match:
            raise ValueError("Expected a public commit URL")
        repo, sha = match.groups()
        if sha in seen:
            if row.get("same_as") != seen[sha] or "code" in row:
                raise ValueError("Duplicate or misdirected annotation")
            continue
        seen[sha] = row["id"]
        label = row["code"]
        if label not in LABELS or not row["comment"].strip():
            raise ValueError("Invalid annotation")
        if label == "Changed":
            changes[row["id"]] = (repo, sha)
        totals[label] += 1
    if set(changes) != POSITIVE or totals != {"Changed": 6, "Scope": 8, "Other": 23}:
        raise ValueError("Reconcile the manuscript with the annotation ledger")
    return totals, changes


def marked(patch, prefix):
    return "\n".join(row[1:].strip() for row in patch.splitlines() if row.startswith(prefix))


def numerical(tag, files):
    """Check explicit value pairs. This cannot establish that any workflow actually ran."""
    if tag not in POSITIVE:
        raise ValueError("Expected an annotated change")
    if tag == "B3":
        patch = files[SWIFT]
        return (
            '"cpuUser":' in patch
            and '"max": 170000000' in marked(patch, "-")
            and '"max": 160000000' in marked(patch, "+")
            and '"min": 160000000' in marked(patch, "-")
            and '"min": 150000000' in marked(patch, "+")
        )
    if tag == "D3":
        for scope, limit in [("desktop", 2100), ("mobile", 11000)]:
            patch = files[f".lighthouserc.{scope}.json"]
            for prefix, n in [("-", 2500), ("+", limit)]:
                changed = marked(patch, prefix)
                if not re.search(
                    r'"largest-contentful-paint":\s*\[\s*"error",\s*\{\s*"maxNumericValue":\s*'
                    + str(n)
                    + r"\s*}",
                    changed,
                ):
                    return False
        return True
    patch = files[".github/workflows/bench.yml"]
    return 'alert-threshold: "120%"' in marked(patch, "-") and 'alert-threshold: "150%"' in marked(
        patch, "+"
    )


def check_sources(changes):
    for tag, (repo, sha) in changes.items():
        response = requests.get(f"https://api.github.com/repos/{repo}/commits/{sha}", timeout=35)
        response.raise_for_status()
        data = response.json()
        patches = {r["filename"]: r.get("patch", "") for r in data["files"]}
        if data["sha"] != sha or not numerical(tag, patches):
            raise ValueError("Could not verify " + tag)
        print("Checked the numerical edit in", tag)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--check-sources",
        action="store_true",
        help="Request six public commit diffs, without execution or local storage",
    )
    args = p.parse_args()
    totals, changes = counts(json.loads(DATA.read_text()))
    print(sum(totals.values()), "distinct commit identifiers", dict(totals))
    if args.check_sources:
        check_sources(changes)


if __name__ == "__main__":
    main()
