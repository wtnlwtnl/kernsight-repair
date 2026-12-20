"""Collect selected Actions metadata by exact IDs, without accessing logs."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path

import ghrun_ranges as ranges
import pyarrow as pa
import pyarrow.compute as pc
import workflow_history as wh

RUN_COLS = [
    "id",
    "check_suite_id",
    "repository",
    "path",
    "event",
    "run_attempt",
    "head_sha",
    "status",
    "conclusion",
    "run_started_at",
]
COMMON = ["name", "status", "conclusion", "started_at", "completed_at"]
JOB_COLS = ["id", "check_suite_id", *COMMON]
STEP_COLS = ["job_id", "step_number", *COMMON]


def signature(inputs):
    return hashlib.sha256(
        json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def revision_keys(base):
    # Filtering candidates only by file information allows independent run extraction.
    wh.check_file(base, "workflows.csv.gz")
    keys = defaultdict(set)
    for repo, commit, stamp, path, before, new, old, kind, _, _ in wh.records(
        base / "workflows.csv.gz"
    ):
        if not (kind in ("M", "R") and old != new and 1769904000 <= int(stamp) < 1774569600):
            continue
        if (
            wh.FILE.fullmatch(path)
            and wh.FILE.fullmatch(before)
            and wh.BLOB.fullmatch(new)
            and wh.BLOB.fullmatch(old)
        ):
            keys[commit].add((repo, path))
    return keys


def selected_rows(table, col, values):
    found = pc.is_in(table[col], value_set=values)
    return table.filter(found).to_pylist()


def run_projection(table, values, keys):
    found = []
    for r in selected_rows(table, "head_sha", values):
        ts = r["run_started_at"]
        if not ts or not ranges.BEGIN <= ts < ranges.END:
            continue
        rev = r["head_sha"]
        if (r["repository"], r["path"]) not in keys[rev]:
            continue
        found.append([r[c] for c in RUN_COLS])
    return found


def run_groups(base, cache):
    t = time.monotonic()
    keys = revision_keys(base)
    ident = signature([(k, sorted(v)) for k, v in sorted(keys.items())])
    print("revision index", len(keys), round(time.monotonic() - t, 1), flush=True)
    values = pa.array(sorted(keys), type=pa.string())
    root = cache / "runs"
    root.mkdir(parents=True, exist_ok=True)
    meta, proof = ranges.footer("runs", cache)
    for j in range(meta.num_row_groups):
        if not ranges.overlap(meta, j):
            continue
        path = root / f"{j}.json"
        if path.exists():
            doc = json.loads(path.read_text())
            if doc["index"] != ident or doc["footer"] != proof or doc["group"] != j:
                raise ValueError("Invalid resume state")
            continue
        table, hashes = ranges.get("runs", meta, j, RUN_COLS)
        selected = run_projection(table, values, keys)
        ranges.save(
            path,
            {"group": j, "index": ident, "footer": proof, "ranges": [hashes], "rows": selected},
        )
        print("group", j, "exact", len(selected), round(time.monotonic() - t, 1), flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data/workflows"))
    cli.add_argument("--cache", type=Path, default=Path("data/ghruns"))
    args = cli.parse_args()
    run_groups(args.data, args.cache)


if __name__ == "__main__":
    main()
