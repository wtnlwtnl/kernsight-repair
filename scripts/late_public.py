"""Optional fresh, rate-limited public Actions metadata pass on the recent frame.

Does not fetch logs, user profiles, artifacts or secrets. Never updates
existing outputs. Reanalysis of the archived pass uses late_study.py.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import late_sources
import late_study as study
import recent_limits
import requests
import workflow_syntax as syntax


def now():
    return datetime.now(timezone.utc).date().isoformat()


def get(repo, suffix, params):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or {".", ".."} & set(repo.split("/")):
        raise ValueError("Invalid public repository name")
    if not re.fullmatch(r"runs(?:/[1-9][0-9]*/jobs)?", suffix):
        raise ValueError("Metadata requests only")
    url = f"https://api.github.com/repos/{repo}/actions/{suffix}"
    time.sleep(1)
    response = requests.get(
        url,
        params=params,
        headers={"Accept": "application/vnd.github+json"},
        timeout=(10, 45),
        allow_redirects=False,
    )
    if response.status_code in {403, 429}:
        raise ValueError("Respect the provider's request limit")
    if response.status_code != 200:
        return {"error": response.status_code}
    return response.json()


def project(obj, fields):
    return {k: obj.get(k) for k in fields.split()}


def record(repo, rev, files, event):
    if not syntax.old.GIT.fullmatch(rev) or event not in study.EVENTS:
        raise ValueError("Wrong target")
    listing = get(repo, "runs", {"head_sha": rev, "event": event, "per_page": 100})
    source = {"date": now(), "repo": repo, "commit": rev, "event": event, "files": files}
    if "error" in listing:
        return source | listing
    runs = listing["workflow_runs"]
    exact = [r for r in runs if r["head_sha"] == rev and r["event"] == event]
    matches = [
        project(r, "id head_sha event path run_attempt status") for r in exact if r["path"] in files
    ]
    return source | {
        "total": len(runs),
        "exact": len(exact),
        "matches": sorted(matches, key=lambda r: r["id"]),
    }


def invocation(v):
    return {
        "name": syntax.name_id(v["name"]),
        **project(v, "status conclusion started_at completed_at"),
    }


def page(repo, run):
    listing = get(repo, f"runs/{run}/jobs", {"per_page": 100, "filter": "latest"})
    data = {"date": now(), "repo": repo, "run": run}
    if "error" in listing:
        return data | listing
    jobs = []
    for v in listing["jobs"]:
        row = project(v, "id run_id head_sha run_attempt") | invocation(v)
        row["steps"] = [invocation(q) | {"number": q["number"]} for q in v.get("steps", [])]
        jobs.append(row)
    return data | {"count": listing["total_count"], "jobs": jobs}


def collect(src, dst):
    rows, _ = recent_limits.audit(src)
    roster = late_sources.roster(rows)
    dst.mkdir(exist_ok=True, parents=True)
    listings = dst / "listings.json"
    jobs = dst / "jobs.json"
    if listings.exists() or jobs.exists():
        raise ValueError("Use a new output directory")
    selected = []
    queries = set()
    for event in study.EVENTS:
        batch = [record(r, c, f, event) for r, c, f in roster]
        choices, count = study.choose(roster, batch)
        print(event, count, flush=True)
        queries.update(
            (repo, run) for (repo, rev, path), run in choices.items() if type(run) is int
        )
        selected.extend(batch)
    with listings.open("x") as f:
        json.dump(selected, f, sort_keys=True, indent=2)
        f.write("\n")
    pages = [page(repo, run) for repo, run in sorted(queries)]
    with jobs.open("x") as f:
        json.dump(pages, f, sort_keys=True, indent=2)
        f.write("\n")
    print(len(queries), "job listings", sum(len(p.get("jobs", [])) for p in pages), "jobs")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--selection", type=Path, default=Path("results/late-steps/recent"))
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    collect(args.selection, args.out)
