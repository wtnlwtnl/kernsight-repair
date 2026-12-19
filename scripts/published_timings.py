"""Descriptive margin counts on published performance-selected SWE-Perf examples."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
from package_data import DATA_URL, manifest, obtain

from kernsight.verification import Gate, required_wins


def summarize(items):
    df = pd.DataFrame(items)

    def counts(f):
        a = f.screen >= required_wins()
        b = f.later >= required_wins()
        return {
            "n": len(f),
            "first": int(a.sum()),
            "last": int(b.sum()),
            "both": int((a & b).sum()),
            "first_only": int((a & ~b).sum()),
        }

    return {
        k: {"all": counts(v), "projects": {p: counts(g) for p, g in v.groupby("repo")}}
        for k, v in df.groupby("scope")
    }


def evaluate(data, fetch):
    p = obtain(data / "swe.parquet", DATA_URL, manifest()["dataset"], fetch)
    entries = []
    for r in pd.read_parquet(p).itertuples():
        times = json.loads(r.duration_changes)
        tests = list(r.efficiency_test)
        if not tests or len(times) != 20 or any(set(tests) != set(t) for t in times):
            raise ValueError("Incomplete timing series " + r.instance_id)
        for scope, keys in [("first", tests[:1]), ("sum", tests)]:
            wins = []
            for rec in times:
                base, head = (sum(rec[k][arm] for k in keys) for arm in ("base", "head"))
                if not (0 < base < float("inf") and 0 < head < float("inf")):
                    raise ValueError("Missing or invalid time")
                wins.append(int(head < (1 - Gate().gain) * base))
            entries.append(
                {
                    "repo": r.repo,
                    "id": r.instance_id,
                    "scope": scope,
                    "tests": len(keys),
                    "screen": sum(wins[:10]),
                    "later": sum(wins[10:]),
                }
            )
    return entries


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("data/swe"))
    p.add_argument("--out", type=Path, default=Path("runs/published"))
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    f = args.out / "published.json"
    if args.verify:
        record = json.loads(f.read_text())
        if (
            record["results"] != summarize(record["units"])
            or len({(x["id"], x["scope"]) for x in record["units"]}) != 280
        ):
            raise ValueError("Inconsistent published margin counts")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        items = evaluate(args.data, args.fetch)
        record = {"units": items, "results": summarize(items)}
        f.write_text(json.dumps(record, indent=2) + "\n")
    for scope, r in record["results"].items():
        print(scope, r["all"], r["projects"]["sympy/sympy"])


if __name__ == "__main__":
    main()
