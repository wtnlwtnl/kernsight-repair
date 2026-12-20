"""Export case 4 as a numeric, review-only walkthrough with separate caller checks."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import grade_study
import numpy as np
import pandas as pd
import replay_functions as rf
import replication_study

from kernsight import deadline_review, deadlines, inspection, minimal, monitor, pilot, scope

ROOT = Path(__file__).resolve().parents[1]
FILES = ("history.csv", "blocks.csv", "checks.csv", "probe.json", "review.json")
KEYS = ("d377cc9", "65bca65", "235113e")


def run(data):
    """Small independent boundary examples, restricted to the reviewed historical code."""
    manifest = rf.manifest()
    tests = {}
    for mask in (0, 1, 5):
        tags = (
            "optimized" if mask & 1 else "base",
            "optimized",
            "optimized" if mask & 4 else "base",
        )
        count, last, dup = (
            rf.load(data, key, tag, manifest[key]) for key, tag in zip(KEYS, tags, strict=True)
        )
        series = pd.Series([2, 2, 4, np.nan, 5, 6]).groupby([1, 1, 0, 0, 0, 0])
        frame = pd.DataFrame(
            {"x": [1.0, np.nan, 3.0, np.nan], "y": [0, 0, np.nan, np.nan]},
            index=[7, 9, 13, 17],
            dtype="Float64",
        )
        empty = frame.copy()
        empty[:] = pd.NA
        pairs = pd.DataFrame({"x": [7, 7, 7, 1, 7], "y": [2, 9, 2, 1, 2]}, index=[1, 1, 3, 4, 2])
        values = {
            "group_exclude_nan": count(series).to_dict() == {0: 3, 1: 1},
            "group_include_nan": count(series, dropna=False).to_dict() == {0: 4, 1: 1},
            "nullable_last": bool(last(frame, how="last") == 13),
            "all_missing": last(empty, how="last") is None,
            "duplicate_key": dup(pairs, ["x"]).tolist() == [False, True, True, False, True],
            "compound_key": dup(pairs, ["x", "y"], keep=False).tolist()
            == [True, False, True, False, True],
        }
        tests[inspection.ARMS[mask]] = values
    return tests


def write(path, header, rows):
    with path.open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(header)
        out.writerows(rows)


def build(root, out, probe, saved):
    s, (trace, rows, _) = next(
        (case, data)
        for case, data in replication_study.cases(root, "discovery")
        if case["index"] == 4
    )
    if tuple(s["keys"]) != KEYS or s["expected"] != 5:
        raise ValueError("Different deployment")
    stream = monitor.Stream.from_records(trace)
    t = stream.first("combined", "contract", 1)
    rank = stream.rank(t)
    goal = minimal.Target(tuple(1.5 * stream.expected[t]), rank[:2])
    p = deadlines.plan(rows[:3], goal, rank)
    if not p or p.rule.default != 5 or p.rule.cases != ((3, 1),):
        raise ValueError("Pilot changed")
    blocks = [row.restrict((0, *pilot.family(rank))) for row in rows[:3]]
    blocks.extend(
        r.restrict(p.arms)
        for r in grade_study.schedule(p.design.n, rows[:10], rows[10:20], rows[20:])
    )
    out.mkdir(parents=True, exist_ok=True)
    h, b = inspection.headers(3)
    write(out / FILES[0], h, ((i, *r.calls, *r.durations) for i, r in enumerate(trace[: t + 1], 1)))
    write(
        out / FILES[1],
        b,
        (
            (i, inspection.ARMS[m], *row.elapsed[m], int(row.valid[m]))
            for i, row in enumerate(blocks, 1)
            for m in row.order
        ),
    )
    tests = run(probe) if probe else json.loads((saved / FILES[3]).read_text())
    (out / FILES[3]).write_text(json.dumps(tests, indent=2) + "\n")
    write(
        out / FILES[2],
        scope.CHECKS,
        (
            (k, m, int(tests["current"][k]), int(ok))
            for m in ("A", "AC")
            for k, ok in tests[m].items()
        ),
    )
    review = deadline_review.review(out / FILES[0], blocks=out / FILES[1], checks=out / FILES[2])
    if review["timing_level"] != 927 or review["certificate"]["decisive_stage"] != "C":
        raise ValueError("Recorded assessment not reproduced")
    (out / FILES[4]).write_text(json.dumps(review, indent=2) + "\n")
    print("Case 4", review["status"], review["certificate"]["applicability"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "results")
    parser.add_argument("--out", type=Path, default=ROOT / "examples" / "deadlines")
    parser.add_argument(
        "--probe", type=Path, help="Re-run checks on pinned, trusted upstream source files"
    )
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        out = Path(tmp) if args.verify else args.out
        build(args.root, out, args.probe, args.out)
        if args.verify and any(
            (out / f).read_bytes() != (args.out / f).read_bytes() for f in FILES
        ):
            raise ValueError("Example differs from the measurements or checks")


if __name__ == "__main__":
    main()
