"""Recount recent isolated deadline changes from pinned, passive workflow snapshots.

No execution, interpolation, network writes or access to run logs. See
docs/late-steps.md for the ordered sampling frame and live metadata rules.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import ci_timeouts as old
import workflow_syntax as syntax
from late_sources import roster

TERMS = (
    '"step timeout" "increase"',
    '"step timeout" "bump"',
    '"timeout-minutes" "step" "increase"',
    '"timeout-minutes" "step" "raise"',
    '"step-level timeout"',
)
SUFFIX = " is:public committer-date:2026-11-01..2026-12-15"


def selection(out):
    pages = json.loads((out / "search.json").read_text())
    seen = set()
    ordered = []
    for term, page in zip(TERMS, pages, strict=True):
        if (
            page["query"] != term + SUFFIX
            or page["sort"] != "best-match"
            or page["topn"] != 20
            or len(page["results"]) > 20
        ):
            raise ValueError("Wrong search frame")
        for x in page["results"]:
            repo, sha = old.COMMIT.fullmatch(x["url"]).groups()
            if sha in seen:
                continue
            seen.add(sha)
            ordered.append((repo, sha))
    return ordered


def manifest(out):
    ordered = selection(out)
    commits = json.loads((out / "commits.json").read_text())
    for (repo, sha), c in zip(ordered, commits, strict=True):
        if (
            (repo, sha) != (c["repo"], c["commit"])
            or c["state"] not in {"ok", "partial", "unavailable"}
            or len({x["file"] for x in c["files"]}) != len(c["files"])
            or any(not old.WORKFLOW.fullmatch(x["file"]) for x in c["files"])
        ):
            raise ValueError("Wrong file ledger or commit")
        if c["state"] == "unavailable":
            if c["files"]:
                raise ValueError("Unavailable change with paths")
        elif not old.GIT.fullmatch(c["parent"]) or c["num_files"] < len(c["files"]):
            raise ValueError("Invalid comparison")
    return commits


def name_counts(raw):
    node = syntax.yaml.compose(raw.decode("utf-8-sig"), Loader=syntax.LOADER)
    used = Counter()
    for key, job in old.mapping(old.mapping(node)["jobs"]).items():
        try:
            spec = old.mapping(job)
        except old.Unsupported:
            return {}
        val = old.identity(spec, "name") if "name" in spec else key
        used[syntax.name_id(val)] += 1
    return used


def inspect(left, right):
    before, after = map(syntax.safe_capture, (left, right))
    if before is None or after is None:
        return {"status": "unsupported", "opportunities": []}
    used = name_counts(right)
    hits = []
    same = 0
    for k in sorted(before.jobs.keys() & after.jobs.keys()):
        a, b = before.jobs[k], after.jobs[k]
        if a.limit != b.limit or not 1 <= b.limit <= 360:
            continue
        same += 1
        strong = {x[0] for x in syntax.compare(a, b)[0]}
        left_names = Counter(s.name for s in a.steps)
        right_names = Counter(s.name for s in b.steps)
        unique = {x.name: i for i, x in enumerate(a.steps) if x.name and left_names[x.name] == 1}
        for j, step in enumerate(b.steps):
            if step.name not in unique or right_names[step.name] != 1:
                continue
            i = unique[step.name]
            original = a.steps[i]
            kind = syntax.change(original.limit, step.limit, a.limit)
            if kind not in {"increase", "remove"}:
                continue
            hits.append(
                {
                    "job": k,
                    "literal_job_name": b.name if b.name and used.get(b.name) == 1 else "",
                    "old_index": i,
                    "index": j,
                    "strict": i == j and i in strong,
                    "same_command": original.program == step.program,
                    "step": step.name,
                    "old": original.limit,
                    "new": step.limit,
                    "kind": kind,
                    "outer": a.limit,
                }
            )
    return {"status": "ok", "same": same, "opportunities": hits}


def snapshots(raw, ledger):
    if any(k is None for k in ledger):
        return {"status": "unavailable", "opportunities": []}
    data = []
    for name in ledger:
        if not old.GIT.fullmatch(name):
            raise ValueError("Invalid Git blob identifier")
        buf = (raw / name).read_bytes()
        if hashlib.sha1(f"blob {len(buf)}\0".encode() + buf).hexdigest() != name:
            raise ValueError("Incorrect file contents")
        data.append(buf)
    return inspect(*data)


def audit(out, raw=None, verify=True):
    commits = manifest(out)
    counts = Counter(revisions=len(commits))
    notes = []
    rows = []
    files = json.loads((out / "files.json").read_text())
    targets = [
        (i, k)
        for i, c in enumerate(commits)
        for k, v in enumerate(c["files"])
        if v["status"] == "modified"
    ]
    p = out / "selected.json"
    old_data = json.loads(p.read_text()) if verify else {}
    for idx, ((i, j), link) in enumerate(zip(targets, files, strict=True)):
        c = commits[i]
        if (
            link["commit_index"] != i
            or link["file_index"] != j
            or any(v is not None and not old.GIT.fullmatch(v) for v in link["snapshots"])
            or len(link["snapshots"]) != 2
        ):
            raise ValueError("Different file position or digest")
        info = snapshots(raw, link["snapshots"]) if raw else old_data["audit"][idx]
        if (
            info["status"] not in ("ok", "unavailable", "unsupported")
            or (info["status"] == "unavailable") != (None in link["snapshots"])
            or (info["status"] != "ok" and info["opportunities"])
        ):
            raise ValueError("Inconsistent audit state")
        counts[info["status"]] += 1
        counts["same_outer_jobs"] += info.get("same", 0)
        notes.append(info)
        for op in info["opportunities"]:
            if (
                syntax.change(op["old"], op["new"], op["outer"]) != op["kind"]
                or op["kind"] not in {"increase", "remove"}
                or op["strict"]
                and not op["same_command"]
                or not old.SHA.fullmatch(op["step"])
            ):
                raise ValueError("Changed opportunity")
            rows.append(
                {**op, "repo": c["repo"], "commit": c["commit"], "file": c["files"][j]["file"]}
            )
    counts.update(
        files=len(files),
        commits_with_modifications=len({i for i, j in targets}),
        partial=sum(c["state"] != "ok" for c in commits),
        all_named=len(rows),
        strict=sum(x["strict"] for x in rows),
        same_command=sum(x["same_command"] for x in rows),
        static_job=sum(bool(x["literal_job_name"]) for x in rows),
    )
    data = {"counts": dict(counts), "audit": notes, "roster": roster(rows)}
    if verify:
        if data != old_data:
            raise ValueError("Different sample")
    elif raw:
        with p.open("x") as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.write("\n")
    else:
        raise ValueError("Supply source snapshots")
    return rows, counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/late-steps/recent"))
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--verify", action="store_true")
    cli = parser.parse_args()
    entries, summary = audit(cli.out, cli.raw, cli.verify)
    print(summary)
    print(len(roster(entries)), "run queries per event")
