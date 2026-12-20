"""Reconcile both parsers' pre-filter links and every eligible job ID within them."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
import zlib
from collections import Counter
from functools import lru_cache
from pathlib import Path

import workflow_history as wh
import workflow_syntax as syntax


def fingerprint(jobs):
    """SHA256 of a sequence of fixed-width job digests and big-endian integer limits."""
    h = hashlib.sha256()
    for k in sorted(jobs):
        if not wh.BLOB.fullmatch(k):
            raise ValueError("Expected a nonempty job digest")
        h.update(bytes.fromhex(k))
        h.update(jobs[k].to_bytes(4, "big"))
    return len(jobs), h.hexdigest()


def read_pairs(source):
    pairs = {}
    with source.open(encoding="ascii") as f:
        for line in f:
            link, n, digest = line.split()
            if not wh.BLOB.fullmatch(link) or not wh.BLOB.fullmatch(digest) or not n.isdecimal():
                raise ValueError("Invalid pair stream")
            pair = bytes.fromhex(link)
            if pair in pairs:
                raise ValueError("Repeated file link")
            pairs[pair] = (int(n), digest)
    return pairs


def diagnose(raw):
    try:
        obj = syntax.capture(zlib.decompress(raw))
    except (
        syntax.yaml.YAMLError,
        syntax.old.Unsupported,
        UnicodeError,
        RecursionError,
        ValueError,
        OverflowError,
    ) as exc:
        # Intentionally omit error text, context and YAML values.
        mark = getattr(exc, "problem_mark", None)
        return {
            "status": type(exc).__name__,
            "line": mark.line + 1 if mark else None,
            "column": mark.column + 1 if mark else None,
        }
    return {"status": "ok", "jobs": len(obj.jobs)}


def audit(rows, files, other):
    totals = Counter(go_paired=len(other), go_jobs=sum(n for n, _ in other.values()))
    differences = []
    seen = set()
    consumed = set()
    h = hashlib.sha256()

    @lru_cache(maxsize=8192)
    def extract(k):
        doc = syntax.safe_capture(zlib.decompress(files[k]))
        return None if doc is None else {job: info.limit for job, info in doc.jobs.items()}

    for i, row in enumerate(rows, 1):
        if i % 500000 == 0:
            print(i, totals["python_paired"], totals["same_link_and_jobs"], flush=True)
        repo, commit, _, name, before, new, old, kind, _, _ = row
        if (
            kind not in ("M", "R")
            or new == old
            or not (wh.FILE.fullmatch(name) and wh.FILE.fullmatch(before))
        ):
            continue
        if not (wh.BLOB.fullmatch(new) and wh.BLOB.fullmatch(old)):
            continue
        a, b = bytes.fromhex(old), bytes.fromhex(new)
        if not files.get(a) or not files.get(b):
            continue
        link = hashlib.sha256(f"{repo}\x00{commit}\x00{name}\x00{new}\x00{old}".encode()).digest()
        if link in seen:
            continue
        seen.add(link)
        go = other.get(link)
        if go is not None:
            consumed.add(link)
        x, y = extract(a), extract(b)
        py = None
        if x is not None and y is not None:
            py = fingerprint({k: v for k, v in x.items() if y.get(k) == v})
            totals["python_paired"] += 1
            totals["python_jobs"] += py[0]
        if py is None and go is None:
            continue
        if py == go:
            totals["same_link_and_jobs"] += 1
            totals["same_jobs"] += py[0]
            h.update(link)
            h.update(bytes.fromhex(py[1]))
            continue
        key = "go_only" if py is None else "python_only" if go is None else "different_jobs"
        totals[key] += 1
        differences.append(
            {
                "link": link.hex(),
                "old": old,
                "new": new,
                "side": key,
                "python": list(py) if py else None,
                "go": list(go) if go else None,
                "left": diagnose(files[a]),
                "right": diagnose(files[b]),
            }
        )
    extract.cache_clear()
    if len(consumed) != len(other):
        raise ValueError("Some Go file links failed the metadata prefilter")
    return {"counts": dict(totals), "equal_stream": h.hexdigest(), "differences": differences}


def validate(report, earlier):
    totals = Counter(report["counts"])
    for k in ("go_paired", "python_paired", "go_jobs", "python_jobs"):
        if totals[k] != earlier[k]:
            raise ValueError(f"Total {k} disagrees with prior run")
    diffs = report["differences"]
    if not wh.BLOB.fullmatch(report["equal_stream"]) or len({d["link"] for d in diffs}) != len(
        diffs
    ):
        raise ValueError("Missing summary digest or duplicate link")
    for k in ("go_only", "python_only", "different_jobs"):
        if totals[k] != sum(row["side"] == k for row in diffs):
            raise ValueError("Difference counts")
    for key in ("go", "python"):
        extra = [row[key] for row in diffs if row[key] is not None]
        if totals[key + "_paired"] != totals["same_link_and_jobs"] + len(extra):
            raise ValueError("File-pair accounting")
        if totals[key + "_jobs"] != totals["same_jobs"] + sum(v[0] for v in extra):
            raise ValueError("Job accounting")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path)
    cli.add_argument("--pairs", type=Path, default=Path("runs/support.txt"))
    cli.add_argument("--base", type=Path, default=Path("results/workflow-validation"))
    cli.add_argument("--out", type=Path, default=Path("runs/workflow-pairs"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if not args.verify and not args.data:
        cli.error("Give --data to parse or --verify to recount")
    earlier = json.loads((args.base / "study.json").read_text())
    dest = args.out / "study.json"
    if args.data:
        t = time.monotonic()
        for name in wh.ARCHIVE:
            wh.check_file(args.data, name)
        other = read_pairs(args.pairs)
        files, _ = wh.index(args.data / "workflows.tar.gz", t)
        report = audit(wh.records(args.data / "workflows.csv.gz"), files, other)
    else:
        report = json.loads(dest.read_text())
    validate(report, earlier)
    if args.verify:
        if report != json.loads(dest.read_text()):
            raise ValueError("File-pair result changed")
    else:
        dest.parent.mkdir(exist_ok=True, parents=True)
        with dest.open("x") as f:
            json.dump(report, f, indent=2, sort_keys=True)
            f.write("\n")
    print(report["counts"])


if __name__ == "__main__":
    main()
