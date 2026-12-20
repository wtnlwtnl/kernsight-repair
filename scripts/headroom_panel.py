"""Observe steps and enclosing job times for the headroom study. Never execute workflows."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import ghrun_collect as collect
import ghrun_panel as join
import headroom_sources as source
import workflow_history as wh


def links(selection):
    """Check the source roster independently of the observed durations."""
    counts = selection["funnel"]
    cohort = selection["cohort"]
    if (
        counts.get("nested", 0) != len(cohort)
        or not counts["exact"] >= counts["completed_push"] >= counts["suite"] >= len(cohort)
        or counts["suite"]
        != sum(v for k, v in counts.items() if k not in ("exact", "completed_push", "suite"))
    ):
        raise ValueError("Source counts disagree")
    # The run verdict is not used for job eligibility or retained in the source roster.
    runs = [{**item["run"], "conclusion": None} for item in cohort]
    if len({r["id"] for r in runs}) != len(runs) or len(join.unique_suites(runs)) != len(runs):
        raise ValueError("Multiple runs or ambiguous suite")
    targets = []
    for item in cohort:
        r = item["run"]
        if (
            not wh.BLOB.fullmatch(item["blob"])
            or not item["jobs"]
            or not wh.REV.fullmatch(r["head_sha"])
        ):
            raise ValueError("Missing workflow source")
        keys = set()
        names = set()
        for spec in item["jobs"]:
            k = spec["job"]
            name = spec["literal_job_name"]
            t = spec["outer"]
            steps = spec["nested"]
            indices = [s[0] for s in steps]
            explicit = [s[1] for s in steps if s[1]]
            if (
                not wh.BLOB.fullmatch(k)
                or k in keys
                or not steps
                or indices != sorted(set(indices))
                or (name and (not wh.BLOB.fullmatch(name) or name in names))
                or len(set(explicit)) != len(explicit)
                or not all(wh.BLOB.fullmatch(s) for s in explicit)
                or not all(
                    type(i) is int
                    and i >= 0
                    and type(b) is int
                    and type(t) is int
                    and 1 <= b < t <= 360
                    for i, _, b in steps
                )
            ):
                raise ValueError("Unsupported source entry")
            keys.add(k)
            names.add(name)
            targets.append(
                {
                    "repo": r["repository"],
                    "commit": r["head_sha"],
                    "file": r["path"],
                    "literal_job_name": name,
                }
            )
    return runs, targets


def fetch(selection, cache):
    runs, targets = links(selection)
    cache.mkdir(parents=True, exist_ok=True)
    a, jobs = join.fetch_children(cache, "jobs", join.unique_suites(runs))
    b, steps = join.fetch_children(cache, "steps", join.chosen_jobs(targets, runs, jobs))
    return {
        "source": collect.signature(selection),
        "jobs": jobs,
        "steps": steps,
        "requests": {"jobs": a, "steps": b},
    }


def validate(selection, data):
    runs, targets = links(selection)
    if data["source"] != collect.signature(selection):
        raise ValueError("Source digest mismatch")
    inputs = selection["runs"]
    proof = {
        "footer": inputs["footer"],
        "groups": [{"group": i, "ranges": ranges} for i, ranges in inputs["ranges"]],
    }
    join.validate(targets, {**data, "runs": runs, "requests": {"runs": proof, **data["requests"]}})


def identify(selection, data):
    """Keep the individual reasons for unmatched jobs and steps for coverage accounting."""
    validate(selection, data)
    jobs = join.by_name(data["jobs"])
    steps = join.by_name(data["steps"])
    seen = set()
    roster = []
    for item in selection["cohort"]:
        r = item["run"]
        for spec in item["jobs"]:
            key = spec["literal_job_name"]
            matches = jobs[r["check_suite_id"], key] if key else []
            assigned = len(matches) == 1
            row = {
                "repo": r["repository"],
                "run": r["id"],
                "job": None,
                "outer": spec["outer"] * 60,
                "static": bool(key),
                "n_jobs": len(matches),
                "duration": None,
                "steps": [],
            }
            if assigned:
                job = matches[0]
                if job["id"] in seen:
                    raise ValueError("Job matched twice")
                seen.add(job["id"])
                row["job"] = job["id"]
            for pos, name, limit in spec["nested"]:
                slots = steps[row["job"], name] if assigned and name else []
                part = {
                    "index": pos,
                    "static": bool(name),
                    "limit": limit * 60,
                    "n_steps": len(slots),
                    "number": None,
                    "duration": None,
                }
                if len(slots) == 1:
                    obs = join.observed(
                        job, slots[0], {"kind": "add", "old": None, "outer": spec["outer"]}
                    )
                    part["number"] = slots[0]["step_number"]
                    if obs is not None:
                        j, s = obs["job_s"], obs["step_s"]
                        if row["duration"] not in (None, j) or int(j) != j or int(s) != s:
                            raise ValueError("Unexpected job or timestamp precision")
                        row["duration"] = int(j)
                        part["duration"] = int(s)
                row["steps"].append(part)
            roster.append(row)
    return roster


def flow(roster):
    steps = [s for r in roster for s in r["steps"]]
    return {
        "repositories": len({r["repo"] for r in roster}),
        "job_candidates": len(roster),
        "unique_static_job": sum(r["static"] for r in roster),
        "job_matches": dict(sorted(Counter(str(r["n_jobs"]) for r in roster).items())),
        "any_timed": sum(r["duration"] is not None for r in roster),
        "complete": sum(all(s["duration"] is not None for s in r["steps"]) for r in roster),
        "steps": len(steps),
        "named_steps": sum(s["static"] for s in steps),
        "step_matches": dict(sorted(Counter(str(s["n_steps"]) for s in steps).items())),
        "timed_steps": sum(s["duration"] is not None for s in steps),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, default=Path("data/headroom"))
    cli.add_argument("--out", type=Path, default=Path("runs/headroom"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    selection = source.read(args.out / "sources.json.gz")
    dest = args.out / "timings.json.gz"
    panel = source.read(dest) if args.verify else fetch(selection, args.cache)
    rows = identify(selection, panel)
    if not args.verify:
        source.write(dest, panel)
    print(flow(rows))
