"""Account for every observed nested limit and replay additive time scenarios offline."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

import ghrun_collect as collect
import headroom_panel as panel
import headroom_sources as source

SCALES = (20, 50, 100)


def passes(time, budget, part, limit, increase, margin):
    # Increase only this step. The enclosing job incurs the same extra seconds.
    added = increase * part
    beyond = 100 * (part - limit) + added
    inside = 100 * (budget - time) - added
    return (beyond >= margin * 100 if margin else beyond > 0) and inside >= margin * 100


def measures(row, complete):
    t, b = row["duration"], row["outer"]
    matched = [(s["duration"], s["limit"]) for s in row["steps"] if s["duration"] is not None]
    if not matched or (complete and len(matched) != len(row["steps"])):
        return None
    if t is None or any(not 0 <= s <= t or not 0 < m < b for s, m in matched):
        raise ValueError("Invalid nested times")
    over_job = t > b
    over_step = any(v > m for v, m in matched)
    item = {
        "job": row["job"],
        "repo": row["repo"],
        "job_over": over_job,
        "step_over": over_step,
        "within": not over_job and not over_step,
    }
    if not item["within"]:
        return item
    flags = {
        "higher": any(v * b > t * m for v, m in matched),
        "high_step_low_job": t * 2 <= b and any(5 * v >= 4 * m for v, m in matched),
    }
    for level in SCALES:
        for guard in (0, 2):
            name = f"extra_{level}_margin_{guard}"
            flags[name] = any(passes(t, b, v, m, level, guard) for v, m in matched)
    return {**item, "step_use": max(s / m for s, m in matched), "job_use": t / b, "flags": flags}


def rate(rows, key):
    by_repo = defaultdict(list)
    for row in rows:
        by_repo[row["repo"]].append(row["flags"][key])
    return {
        "jobs": sum(sum(v) for v in by_repo.values()),
        "repositories": sum(any(v) for v in by_repo.values()),
        "equal_repo": mean(float(mean(v)) for v in by_repo.values()),
        "max_one_repo": max(sum(v) for v in by_repo.values()),
    }


def aggregate(rows):
    eligible = [r for r in rows if r["within"]]
    data = {
        "observed": len(rows),
        "job_over": sum(r["job_over"] for r in rows),
        "step_over": sum(r["step_over"] for r in rows),
        "eligible": len(eligible),
    }
    if not eligible:
        return data
    counts = Counter(r["repo"] for r in eligible)
    data.update(
        {
            "repositories": len(counts),
            "max_one_repo": max(counts.values()),
            "job_median": median(r["job_use"] for r in eligible),
            "step_median": median(r["step_use"] for r in eligible),
            "counts": {k: rate(eligible, k) for k in eligible[0]["flags"]},
        }
    )
    return data


def study(selection, projection):
    rows = panel.identify(selection, projection)
    result = {
        "runs": selection["funnel"],
        "rows": panel.flow(rows),
        "selection": collect.signature(selection),
        "timings": collect.signature(projection),
    }
    for mode in ("complete", "any"):
        observed = [v for r in rows if (v := measures(r, mode == "complete")) is not None]
        result[mode] = aggregate(observed)
        result[mode]["observed_digest"] = collect.signature(observed)
    if (
        result["complete"]["observed"] != result["rows"]["complete"]
        or result["any"]["observed"] != result["rows"]["any_timed"]
    ):
        raise ValueError("Inconsistent eligibility")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/headroom"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    record = study(
        source.read(args.out / "sources.json.gz"), source.read(args.out / "timings.json.gz")
    )
    dest = args.out / "study.json"
    if args.verify:
        if record != json.loads(dest.read_bytes()):
            raise ValueError("Changed headroom study")
    else:
        with dest.open("x") as f:
            json.dump(record, f, indent=2, allow_nan=False)
            f.write("\n")
    print(record)
