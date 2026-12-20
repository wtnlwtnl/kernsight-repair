"""Match every isolated edit by its file-link digest and job, across two parsers."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import workflow_history as original

SIGNATURE = re.compile(r"[a-f0-9]{64}\.[a-f0-9]{64}")


def key(row):
    fields = (row[k] for k in ("repo", "commit", "file", "blob", "old"))
    link = hashlib.sha256("\0".join(fields).encode()).hexdigest()
    return row["repo"], link + "." + row["job"]


def as_rows(primary):
    output = {}
    for row in primary:
        original.verify_event(row)
        if not row["strict"]:
            continue
        k = key(row)
        if k in output:
            raise ValueError("Repeated primary key")
        output[k] = {
            "Outer": row["outer"],
            "Steps": [[i, x or 0, y or 0] for i, _, x, y, _ in row["strict"]],
        }
    return output


def check_rows(other):
    rows = {}
    for repo, entries in other["Edits"].items():
        if not entries or len(entries) > other["Eligible"].get(repo, 0):
            raise ValueError("Missing second denominator")
        for signature, data in entries.items():
            outer = data["Outer"]
            stages = data["Steps"]
            if (
                not SIGNATURE.fullmatch(signature)
                or type(outer) is not int
                or outer <= 0
                or not stages
                or [x[0] for x in stages] != sorted({x[0] for x in stages})
                or any(
                    any(type(v) is not int for v in (i, x, y))
                    or i < 0
                    or not 0 <= min(x, y) <= max(x, y) < min(outer, 361)
                    or x == y
                    for i, x, y in stages
                )
            ):
                raise ValueError("Invalid second projection")
            rows[repo, signature] = data
    return rows


def compare(a, b, left, right):
    """Eligibility is compared by per-project counts only, positives by exact identity."""
    if any(type(n) is not int or n <= 0 for table in (left, right) for n in table.values()):
        raise ValueError("Invalid job count")
    for items, counts in ((a, left), (b, right)):
        if Counter(k[0] for k in items) - Counter(counts):
            raise ValueError("More events than eligible jobs")
    diff = {
        repo: [left.get(repo, 0), right.get(repo, 0)]
        for repo in sorted(left.keys() | right.keys())
        if left.get(repo) != right.get(repo)
    }
    mismatches = [
        {"repo": k[0], "id": k[1], "python": a.get(k), "go": b.get(k)}
        for k in sorted(a.keys() | b.keys())
        if a.get(k) != b.get(k)
    ]
    return {
        "python_jobs": sum(left.values()),
        "go_jobs": sum(right.values()),
        "python_repos": len(left),
        "go_repos": len(right),
        "different_denominators": diff,
        "sum_abs_difference": sum(abs(u - v) for u, v in diff.values()),
        "python_edits": len(a),
        "go_edits": len(b),
        "python_only": len(a.keys() - b.keys()),
        "go_only": len(b.keys() - a.keys()),
        "same_id_different_edit": sum(a[k] != b[k] for k in a.keys() & b.keys()),
        "same_edit": sum(a[k] == b[k] for k in a.keys() & b.keys()),
        "different_edits": mismatches,
    }


def summarize(history, other):
    study = json.loads((history / "study.json").read_text())
    units = original.read(history / "denominators.jsonl.gz")
    ledger = original.read(history / "transitions.jsonl.gz")
    counted = original.summarize(units, ledger)
    archive = study["archive"]
    total = counted["all"]["totals"]
    if (
        study != {"archive": archive, **counted}
        or other["SHA256"] != archive["sha256"]
        or other["Files"] != sum(archive["blobs"].values())
        or other["Keyword"] != archive["blobs"]["keyword"]
        or other["Versions"] != archive["versions"]
        or other["Different"] != total["different"]
        or not 0 <= other["Supported"] <= other["Keyword"]
        or not 0 <= other["Paired"] <= total["keyword"]
    ):
        raise ValueError("Sources or candidate populations differ")
    left = {
        row["repo"]: row["eligible"]
        for row in units
        if row["stratum"] == "all" and row.get("eligible")
    }
    return {
        "go": other["Go"],
        "python_paired": total["paired_files"],
        "go_paired": other["Paired"],
        **compare(as_rows(ledger), check_rows(other), left, other["Eligible"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=Path("results/workflow-history"))
    parser.add_argument("--out", type=Path, default=Path("runs/workflow-validation"))
    parser.add_argument("--data", type=Path)
    parser.add_argument("--checker", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if bool(args.checker) != bool(args.data) or not (args.data or args.verify):
        parser.error("Use --checker and --data together or --verify to recount")
    out = args.out
    log, report = out / "projection.json.gz", out / "study.json"
    if args.data:
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / "projection.json"
            subprocess.run([args.checker.resolve(), args.data, dest], check=True)
            data = json.loads(dest.read_bytes())
    else:
        data = json.loads(gzip.decompress(log.read_bytes()))
    table = summarize(args.history, data)
    if args.verify:
        if data != json.loads(gzip.decompress(log.read_bytes())) or table != json.loads(
            report.read_text()
        ):
            raise ValueError("Projection changed")
    else:
        out.mkdir(parents=True, exist_ok=True)
        with log.open("xb") as f:
            f.write(gzip.compress(json.dumps(data, sort_keys=True).encode(), mtime=0))
        with report.open("x") as f:
            json.dump(table, f, sort_keys=True, indent=2)
            f.write("\n")
    print({k: v for k, v in table.items() if not k.startswith("different_")})


if __name__ == "__main__":
    main()
