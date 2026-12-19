"""Export a small reviewable example from mixed case 51, with separate caller checks."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import grade_study as gs
import numpy as np
import pandas as pd
import replay_functions as rf
import replication_study as rep

from kernsight import inspection, minimal, monitor, pilot, ranges, scope

ROOT = Path(__file__).resolve().parents[1]
FILES = ("history.csv", "blocks.csv", "read.csv", "write.csv", "checks.json")
KEYS = ("235113e", "2540554", "d377cc9")


def probe(data, versions):
    """Additional small caller tests. The write check is stricter than NumPy's API."""
    manifest = rf.manifest()
    a, b, c = [rf.load(data, k, tag, manifest[k]) for k, tag in zip(KEYS, versions, strict=True)]
    frame = pd.DataFrame({"a": [0, 2, 2, -1], "b": [3, 2, 1, 0]})
    flags = a(frame, ["a"])
    dtype = np.dtype(
        {"names": list("abc"), "formats": ["i4"] * 3, "offsets": [0, 8, 16], "itemsize": 24}
    )
    src = np.zeros(7, dtype=dtype)
    expected = np.arange(21, dtype=np.int32).reshape(7, 3)
    for j, name in enumerate("abc"):
        src[name] = expected[:, j]
    group = pd.Series([2, 2, 4, np.nan, 5, 6]).groupby([1, 1, 0, 0, 0, 0])
    counts = c(group)
    original = src.copy()
    copied = b(src, copy=True)
    copied[0, 0] = -4
    isolated = bool(np.array_equal(original, src)) and not np.shares_memory(copied, src)
    matrix = b(src)
    equal = matrix.dtype == expected.dtype and np.array_equal(matrix, expected)
    matrix[0, 0] = -3
    return {
        "values": {
            "duplicates": flags.tolist() == [False, False, True, False],
            "group_counts": counts.to_dict() == {0: 3, 1: 1},
            "matrix": bool(equal),
            "explicit_copy": isolated,
        },
        "shares_memory": bool(np.shares_memory(src, matrix)),
        "strides": list(matrix.strides),
        "input_value": int(original["a"][0]),
        "after_output_write": int(src["a"][0]),
        "write_isolated": bool(np.array_equal(original, src)),
    }


def write(path, header, rows):
    with path.open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(header)
        out.writerows(rows)


def export(root, out, data, saved):
    spec, (trace, rows, _) = next(
        (s, r) for s, r in rep.cases(root, "discovery") if s["index"] == 51
    )
    if tuple(spec["keys"]) != KEYS or spec["expected"] != 6:
        raise ValueError("Unexpected deployment")
    stream = monitor.Stream.from_records(trace)
    t = stream.first("combined", "contract", 1)
    rank = stream.rank(t)
    goal = minimal.Target(tuple(1.5 * stream.expected[t]), rank[:2])
    pick = pilot.nominate(rows[:3], goal, rank, rule="separate")
    if pick.mask != 6:
        raise ValueError("Changed nomination")
    trial = ranges.Trial(pick, 26)
    sparse = [r.restrict((0, *pilot.family(rank))) for r in rows[:3]]
    for row in gs.schedule(13, rows[:10], rows[10:20], rows[20:]):
        if trial.needed:
            sparse.append(row.restrict(trial.needed))
            trial.add(sparse[-1])
    decision = trial.result()
    head, arm = inspection.headers(3)
    out.mkdir(exist_ok=True, parents=True)
    write(
        out / FILES[0], head, ((i, *r.calls, *r.durations) for i, r in enumerate(trace[: t + 1], 1))
    )
    write(
        out / FILES[1],
        arm,
        (
            (i, inspection.ARMS[m], *r.elapsed[m], int(r.valid[m]))
            for i, r in enumerate(sparse, 1)
            for m in r.order
        ),
    )
    checks = (
        {
            "current": probe(data, ("optimized", "base", "base")),
            "BC": probe(data, ("optimized", "optimized", "optimized")),
        }
        if data
        else json.loads((saved / FILES[-1]).read_text())
    )
    (out / FILES[-1]).write_text(json.dumps(checks, indent=2) + "\n")
    old, new = checks["current"], checks["BC"]
    values = [(k, "BC", int(v), int(new["values"][k])) for k, v in old["values"].items()]
    write(out / FILES[2], scope.CHECKS, values)
    values.append(
        ("output_write_isolated", "BC", int(old["write_isolated"]), int(new["write_isolated"]))
    )
    write(out / FILES[3], scope.CHECKS, values)
    for scenario, status in zip(FILES[2:4], ("review_candidate", "behavior_loss"), strict=True):
        res = inspection.review(out / FILES[0], blocks=out / FILES[1], checks=out / scenario)
        if (
            res["status"] != status
            or res["timing_range"] != inspection.box(decision.level)
            or res["observed_executions"] != decision.cost
        ):
            raise ValueError("Unexpected caller result")
        print(scenario, status, decision)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT / "results")
    p.add_argument("--out", type=Path, default=ROOT / "examples" / "range")
    p.add_argument(
        "--probe", type=Path, help="Execute the trusted historical routines in this folder"
    )
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    with TemporaryDirectory() as tmp:
        out = Path(tmp) if args.verify else args.out
        export(args.root, out, args.probe, args.out)
        if args.verify and any(
            (out / k).read_bytes() != (args.out / k).read_bytes() for k in FILES
        ):
            raise ValueError("Changed observations")


if __name__ == "__main__":
    main()
