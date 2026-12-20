"""Exact-head workflow/step matches using compact public metadata, never run logs.

No network is needed. Snapshot and coverage limits are in docs/late-steps.md.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import late_sources as hist
import recent_limits as recent

EVENTS = ("push", "pull_request")


def read(p):
    return json.loads(p.read_text())


def key(row):
    return (row["repo"], row["commit"], row["file"])


def choose(roster, raw):
    """Keep the lowest completed first attempt per file per requested event."""
    inventory = Counter()
    selected = {}
    if len(roster) != len(raw):
        raise ValueError("Missing query")
    for (repo, rev, files), r in zip(roster, raw, strict=True):
        if (repo, rev, files) != (r["repo"], r["commit"], r["files"]) or r["event"] not in EVENTS:
            raise ValueError("Unexpected query")
        date.fromisoformat(r["date"])
        inventory["queries"] += 1
        if "error" in r:
            if "matches" in r or "total" in r:
                raise ValueError("An error cannot supply evidence")
            inventory["error_" + str(r["error"])] += 1
            for f in files:
                selected[(repo, rev, f)] = "query_error"
            continue
        if not (0 <= len(r["matches"]) <= r["exact"] <= r["total"] <= 100):
            raise ValueError("Impossible run count")
        if any(
            x["event"] != r["event"]
            or x["head_sha"] != rev
            or x["path"] not in files
            or type(x["id"]) is not int
            or x["id"] <= 0
            or type(x["run_attempt"]) is not int
            or x["run_attempt"] < 1
            for x in r["matches"]
        ):
            raise ValueError("Wrong run identity")
        ids = [v["id"] for v in r["matches"]]
        if sorted(set(ids)) != ids:
            raise ValueError("Repeated or unordered run")
        inventory.update(
            empty=r["total"] == 0,
            at_capacity=r["total"] == 100,
            listed=r["total"],
            exact=r["exact"],
            path=len(ids),
        )
        for f in files:
            match = [x for x in r["matches"] if x["path"] == f]
            options = [x for x in match if x["status"] == "completed" and x["run_attempt"] == 1]
            inventory["files_with_run"] += bool(options)
            fail = (
                "missing_head"
                if not r["exact"]
                else ("missing_file" if not match else "attempt_or_status")
            )
            selected[(repo, rev, f)] = options[0]["id"] if options else fail
    return selected, dict(inventory)


def status(v):
    return v["status"] == "completed" and v["conclusion"] == "success"


def times(job, step):
    try:
        a, b, c, d = (
            datetime.fromisoformat(v[q + "_at"].replace("Z", "+00:00"))
            for v, q in (
                (job, "started"),
                (step, "started"),
                (step, "completed"),
                (job, "completed"),
            )
        )
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
    if (
        not all(x.utcoffset() == timedelta(0) and x.microsecond == 0 for x in (a, b, c, d))
        or not a <= b <= c <= d
    ):
        return None
    return int((d - a).total_seconds()), int((c - b).total_seconds())


def match(op, run, page):
    if "error" in page:
        return {"status": "job_query_error"}
    if page.get("count") is not None and page["count"] != len(page["jobs"]):
        return {"status": "incomplete_jobs"}
    if page.get("count") is None and len(page["jobs"]) >= 30:
        return {"status": "uncertain_jobs"}
    if len({x["id"] for x in page["jobs"]}) != len(page["jobs"]):
        raise ValueError("Repeated job identity")
    if any(
        x["run_id"] != run or x["run_attempt"] != 1 or x["head_sha"] != op["commit"]
        for x in page["jobs"]
    ):
        return {"status": "wrong_identity"}
    jobs = [v for v in page["jobs"] if v["name"] == op["literal_job_name"]]
    if len(jobs) != 1:
        return {"status": "absent_job" if not jobs else "multiple_jobs"}
    job = jobs[0]
    steps = [v for v in job["steps"] if v["name"] == op["step"]]
    if len(steps) != 1:
        return {
            "status": "absent_step" if not steps else "multiple_steps",
            "job_complete": status(job),
        }
    step = steps[0]
    info = {
        "job": job["id"],
        "number": step["number"],
        "job_complete": status(job),
        "step_complete": status(step),
    }
    if not status(job) or not status(step):
        return {"status": "job_verdict" if not status(job) else "step_verdict", **info}
    t = times(job, step)
    if t is None:
        return {"status": "timestamps", **info}
    outer, inner = t
    past = inner - 60 * op["old"]
    left = 60 * op["outer"] - outer
    fits = inner <= 60 * op["new"] if op["new"] is not None else None
    return {
        **info,
        "status": "witness" if past >= 2 and left >= 2 else "measured",
        "seconds": inner,
        "job_seconds": outer,
        "over_old": past,
        "under_outer": left,
        "fits_new": fits,
    }


def summarize(data):
    complete = [r for r in data if "seconds" in r]
    hit = [r for r in complete if r["status"] == "witness"]
    return {
        "n": len(data),
        "losses": dict(Counter(r["status"] for r in data)),
        "zero": sum(not r["seconds"] for r in complete),
        "timed": len(complete),
        "unsuccessful_jobs": sum(r.get("job_complete") is False for r in data),
        "unsuccessful_steps": sum(r.get("step_complete") is False for r in data),
        "past_old": sum(r["over_old"] >= 2 for r in complete),
        "witnesses": len(hit),
        "fits_new": sum(r["fits_new"] is True for r in hit),
        "removed": sum(r["fits_new"] is None for r in hit),
    }


def study(path, rows, names=None):
    first = hist.roster(rows)
    raw = read(path / "listings.json")
    if len(raw) != len(first) * len(EVENTS):
        raise ValueError("Missing listings")
    jobs = read(path / "jobs.json")
    at = {(x["repo"], x["run"]): x for x in jobs}
    if len(at) != len(jobs):
        raise ValueError("Duplicate job query")
    need = set()
    result = {}
    for e in EVENTS:
        lookup, count = choose(first, [r for r in raw if r["event"] == e])
        need.update((r, run) for (r, c, f), run in lookup.items() if type(run) is int)
        detail = []
        for i, op in enumerate(rows):
            if not op["literal_job_name"] or not op["step"]:
                entry = {"status": "missing_static_name"}
            elif names is not None and names[i] != (1, 1):
                entry = {"status": "duplicate_source"}
            else:
                run = lookup[key(op)]
                if type(run) is str:
                    entry = {"status": run}
                else:
                    page = at[op["repo"], run]
                    date.fromisoformat(page["date"])
                    entry = {"run": run, **match(op, run, page)}
            detail.append({"row": i, **entry})
        stats = {
            "strict": summarize(
                [v for v, op in zip(detail, rows, strict=True) if op.get("strict", True)]
            )
        }
        if names is None:
            stats.update(
                same_command=summarize(
                    [v for v, op in zip(detail, rows, strict=True) if op["same_command"]]
                ),
                all_named=summarize(detail),
            )
        result[e] = {"queries": count, "groups": stats, "details": detail}
    if need != set(at):
        raise ValueError("Incomplete or extra job queries")
    return result


def run(root, out, verify):
    first = hist.edits(root)
    counts = hist.validate(first, read(out / "names.json"))
    latest, notes = recent.audit(out / "recent")
    details = {
        "history": study(out, first, counts),
        "recent": study(out / "recent", latest),
        "screen": dict(notes),
    }
    p = out / "study.json"
    if verify:
        if details != read(p):
            raise ValueError("Study changed")
    else:
        with p.open("x") as f:
            json.dump(details, f, indent=2, sort_keys=True)
            f.write("\n")
    for k in ("history", "recent"):
        for name, r in details[k].items():
            print(k, name, r["queries"], r["groups"]["strict"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/late-steps"))
    cli.add_argument("--verify", action="store_true")
    arg = cli.parse_args()
    run(arg.root, arg.out, arg.verify)
