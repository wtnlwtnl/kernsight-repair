"""Decision-time sensitivity, holding every previously recorded alarm fixed."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BUDGET = 120


def clocks(data):
    t = pd.read_parquet(
        data / "cases.parquet",
        columns=["dataset", "time_start", "n_timesteps", "inject_time", "time_end"],
    )
    if not (t.time_start + t.n_timesteps - 1 == t.time_end).all():
        raise ValueError("Unknown gap in RCAEval")
    last = t.time_start + (t.n_timesteps // 5) * 5 - 1
    if (last - t.inject_time < BUDGET).any():
        raise ValueError("The fixed deadline may be censored")
    return {
        k: {"n": len(v), "min_followup_s": int((last.loc[v.index] - v.inject_time).min())}
        for k, v in t.groupby("dataset")
    }


def deadlines(t):
    if (
        t.duplicated(["recording", "method"]).any()
        or t.groupby("recording").size().nunique() != 1
        or t.groupby("method").size().nunique() != 1
        or t.groupby("recording").dataset.nunique().ne(1).any()
        or not t.detected.eq(t.delay.notna()).all()
        or not t.delay.dropna().between(0, BUDGET).all()
        or not t.yield1.between(0, t.detected).all()
        or not t.yield3.between(t.yield1, t.detected).all()
        or (t.early + t.detected > 1).any()
    ):
        raise ValueError("Invalid first-decision archive")
    by = {}
    for m, z in t.groupby("method"):
        rows = {}
        for limit in [5, 10, 15, 20, 30, 45, 60, 90, 120]:
            match = z.delay <= limit
            rows[str(limit)] = {
                "detected": int(match.sum()),
                "correct": float(z.loc[match, "yield1"].sum()),
                "yield1": float((z.yield1 * match).mean()),
                "yield3": float((z.yield3 * match).mean()),
            }
        # Integrate the all-record cumulative correct-diagnosis fraction.
        left = (1 - z.delay / BUDGET).fillna(0)
        by[m] = {
            "n": len(z),
            "early": int(z.early.sum()),
            "mean_remaining_seconds": float((left * BUDGET * z.yield1).mean()),
            "area": float((left * z.yield1).mean()),
            "deadlines": rows,
        }
    return by


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, default=ROOT / "results")
    cli.add_argument("--data", type=Path)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    file = args.results / "windows.json"
    if args.write and not args.data:
        cli.error("--write requires the raw RCAEval index via --data")
    if args.data:
        check = clocks(args.data)
    else:
        check = json.loads(file.read_text())["coverage"]
    t = pd.read_csv(args.results / "units/rcaeval.csv.gz")
    n = t.groupby("dataset").recording.nunique().to_dict()
    if {k: v["n"] for k, v in check.items()} != n or min(
        r["min_followup_s"] for r in check.values()
    ) < BUDGET:
        raise ValueError("Insufficient observation time")
    result = {"coverage": check, "methods": deadlines(t)}
    if args.write:
        file.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    elif json.loads(file.read_text()) != result:
        raise ValueError("Recomputed deadline credits differ")
    print(
        "Verified first-decision curves for",
        sum(n.values()),
        "records and",
        len(result["methods"]),
        "methods",
    )


if __name__ == "__main__":
    main()
