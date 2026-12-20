"""Cross-check aggregate indicators against the archived job pairs, never replacing a revision."""

from __future__ import annotations

import argparse
import gzip
import json
import re
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

KEYS = ("timeout", "stall", "performance", "instability", "failure", "amount", "step")
REASONS = KEYS[1:4]
TAGS = ("long_run", "stall", "intermittent", "other", "unclear", "unreadable")
DEFAULT = Path("results")


def corpus(results):
    with gzip.open(results / "workflow-history" / "transitions.jsonl.gz", "rt") as f:
        rows = [v for v in map(json.loads, f) if v["strict"]]
    repos = defaultdict(set)
    for row in rows:
        repos[row["commit"]].add(row["repo"])
    counts = (len(rows), len(repos), sum(map(len, repos.values())), len({r["repo"] for r in rows}))
    if counts != (867, 196, 202, 102):
        raise ValueError("Changed workflow census")
    return rows, {key: sorted(repos[key]) for key in sorted(repos)}


def hit(keys):
    return "timeout" in keys and any(x in keys for x in REASONS)


def validate(repos, entries):
    labels = {}
    for (key, orgs), item in zip(repos.items(), entries, strict=True):
        if key != item["sha"] or item["repo"] not in orgs:
            raise ValueError("Changed revision or repository")
        if item.get("missing"):
            if set(item) != {"sha", "repo", "missing"} or item["missing"] is not True:
                raise ValueError("Unexpected error field")
        else:
            if set(item) != {"sha", "repo", "digest", "full", "title"} or not re.fullmatch(
                r"[0-9a-f]{64}", item["digest"]
            ):
                raise ValueError("Unexpected message projection")
            for k in ("title", "full"):
                if item[k] != [x for x in KEYS if x in item[k]]:
                    raise ValueError("Unknown or repeated term")
            if not set(item["title"]) <= set(item["full"]):
                raise ValueError("Title hit missing in whole description")
        labels[key] = item
    return labels


def units(rows, key):
    groups = defaultdict(set)
    for i, r in enumerate(rows):
        k = {"job": i, "repository": r["repo"], "revision": r["commit"]}[key]
        groups[k].add(r["commit"])
    return groups


def counts(rows, labels, unit):
    groups = units(rows, unit)
    result = {"total": len(groups)}
    selected = [
        [labels[sha] for sha in hashes if not labels[sha].get("missing")]
        for hashes in groups.values()
    ]
    result["readable"] = sum(map(bool, selected))
    result["complete"] = sum(
        all(not labels[sha].get("missing") for sha in hashes) for hashes in groups.values()
    )
    for scope in ("title", "full"):
        contents = [[x[scope] for x in group] for group in selected]
        result[scope] = {
            "positive": sum(any(hit(y) for y in items) for items in contents),
            "counts": {
                term: sum(any(term in y for y in items) for items in contents) for term in KEYS
            },
            "timeout_with": {
                term: sum(any("timeout" in y and term in y for y in items) for items in contents)
                for term in KEYS[1:]
            },
        }
    return result


def contexts(labels):
    primary, other = [], []
    for key in sorted(labels):
        entry = labels[key]
        if not entry.get("missing"):
            (primary if hit(entry["full"]) else other).append(key)
    return {"positive": primary[:40], "negative": other[:10]}


def review(inspected, sample):
    target = [key for values in sample.values() for key in values]
    if len(inspected) != len(target):
        raise ValueError("Missing contextual checks")
    by_sha = {}
    for key, r in zip(target, inspected, strict=True):
        tags = r["tags"]
        if r["sha"] != key or set(r) != {"sha", "tags", "grounds"}:
            raise ValueError("Changed contextual case")
        if (
            not tags
            or tags != [t for t in TAGS if t in tags]
            or (len(tags) > 1 and any(t in TAGS[-2:] for t in tags))
        ):
            raise ValueError("Unexpected or conflicting categories")
        if not isinstance(r["grounds"], str) or not r["grounds"].strip():
            raise ValueError("No contextual note")
        by_sha[key] = tags

    def describe(keys):
        tally = Counter(x for k in keys for x in by_sha[k])
        return {
            "examined": len(keys),
            "explained": len(keys) - tally["unclear"] - tally["unreadable"],
            "tags": {k: tally[k] for k in TAGS},
        }

    return {k: describe(v) for k, v in sample.items()}


def language(rows, labels):
    directions = defaultdict(set)
    overlap = Counter()
    for r in rows:
        directions[r["commit"]].update(c[1] for c in r["strict"])
    for key in directions:
        if labels[key].get("missing"):
            continue
        values = labels[key]["full"]
        if "timeout" in values:
            overlap[tuple(k in values for k in REASONS)] += 1
    groups = {k: counts(rows, labels, k) for k in ("revision", "repository", "job")}
    group_by = {key: "mixed" if len(v) > 1 else next(iter(v)) for key, v in directions.items()}
    return {
        "counts": groups,
        "directions": {
            k: counts([v for v in rows if group_by[v["commit"]] == k], labels, "revision")
            for k in sorted(set(group_by.values()))
        },
        "timeout_overlap": {
            "".join(str(int(x)) for x in key): overlap[key] for key in product((0, 1), repeat=3)
        },
    }


def study(results, out, *, preview=False):
    rows, repos = corpus(results)
    labels = validate(repos, json.loads((out / "indicators.json").read_bytes()))
    data = {
        k: language(items, labels)
        for k, items in (("census", rows), ("schema", [r for r in rows if r["schema"]]))
    }
    selected = contexts(labels)
    print("Context sample", {k: len(v) for k, v in selected.items()})
    if not preview:
        data["context"] = review(json.loads((out / "context.json").read_bytes()), selected)
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, default=DEFAULT)
    cli.add_argument("--out", type=Path, default=DEFAULT / "timeout-framing")
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--preview", action="store_true")
    modes.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    doc = study(args.results, args.out, preview=args.preview)
    for group in ("census", "schema"):
        for k, r in doc[group]["counts"].items():
            print(
                group,
                k,
                r["total"],
                r["readable"],
                r["title"]["positive"],
                r["full"]["positive"],
                r["full"]["counts"],
            )
    file = args.out / "study.json"
    if args.verify:
        if json.loads(file.read_bytes()) != doc:
            raise ValueError("Changed indicators or audit")
    elif not args.preview:
        with file.open("x") as f:
            json.dump(doc, f, indent=2)
            f.write("\n")
