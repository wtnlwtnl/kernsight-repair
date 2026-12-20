"""Derive anonymous plot coordinates for complete jobs after the main headroom analysis."""

from __future__ import annotations

import argparse
import json
from fractions import Fraction
from pathlib import Path

import headroom_panel as panel
import headroom_sources as source
import headroom_study as summary


def observed(folder):
    selection = source.read(folder / "sources.json.gz")
    steps = source.read(folder / "timings.json.gz")
    rows = panel.identify(selection, steps)
    expected = json.loads((folder / "study.json").read_text())
    data = []
    repositories = {}
    for row in rows:
        result = summary.measures(row, True)
        if result is None or not result["within"]:
            continue
        common = result["flags"]
        repo = repositories.setdefault(row["repo"], len(repositories) + 1)
        tightest = max(row["steps"], key=lambda s: Fraction(s["duration"], s["limit"]))
        data.append(
            {
                "group": repo,
                "seconds": row["duration"],
                "budget": row["outer"],
                "step_s": tightest["duration"],
                "step_budget": tightest["limit"],
                "steps": len(row["steps"]),
                "step_higher": common["higher"],
                "high_low": common["high_step_low_job"],
                "extra": [common[f"extra_{v}_margin_2"] for v in summary.SCALES],
            }
        )
    if (
        len(data) != expected["complete"]["eligible"]
        or len(repositories) != expected["complete"]["repositories"]
        or sum(r["step_higher"] for r in data) != expected["complete"]["counts"]["higher"]["jobs"]
    ):
        raise ValueError("Wrong cohort or ratios")
    for i, s in enumerate(summary.SCALES):
        n = sum(r["extra"][i] for r in data)
        if n != expected["complete"]["counts"][f"extra_{s}_margin_2"]["jobs"]:
            raise ValueError("Wrong arithmetic intervention")
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("runs/headroom"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    rows = observed(args.out)
    file = args.out / "points.json"
    if args.verify:
        if rows != json.loads(file.read_text()):
            raise ValueError("Changed coordinates")
    else:
        with file.open("x") as f:
            json.dump(rows, f, allow_nan=False, separators=(",", ":"))
            f.write("\n")
    print(len(rows), "jobs and", sum(r["steps"] for r in rows), "observed steps")
