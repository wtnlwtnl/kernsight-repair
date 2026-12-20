"""Join active push runs to a historical workflow edit, then to the job and step by name."""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import ghrun_collect as source
import ghrun_ranges as ranges
import pyarrow as pa
import pyarrow.compute as pc
import workflow_history as history
from workflow_syntax import name_id


def cases(path):
    selected = []
    for record in history.read(path / "transitions.jsonl.gz"):
        history.verify_event(record)
        if "overlap" not in history.categories(record["repo"], record["date"], record["schema"]):
            continue
        shared = {
            k: record[k]
            for k in ("repo", "commit", "file", "date", "blob", "outer", "job", "literal_job_name")
        }
        shared["before_blob"] = record["old"]
        for i, kind, old, new, step in record["strict"]:
            selected.append(
                {
                    **shared,
                    "type": "strict",
                    "index": i,
                    "step": step,
                    "kind": kind,
                    "old": old,
                    "new": new,
                }
            )
        for (_, j, kind, old, new), step in zip(record["weak"], record["weak_names"], strict=True):
            if step:
                selected.append(
                    {
                        **shared,
                        "type": "weak",
                        "index": j,
                        "step": step,
                        "kind": kind,
                        "old": old,
                        "new": new,
                    }
                )
    return selected


def run_key(r):
    return r["repo"], r["commit"], r["file"]


def ts(s):
    if not s:
        return None
    value = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Need UTC offset")
    return value.timestamp()


def permission(row):
    return (
        row["event"] == "push"
        and row["run_attempt"] == 1
        and row["status"] == "completed"
        and ranges.BEGIN <= row["run_started_at"] < ranges.END
    )


def runs_from_cache(cache, targets):
    wanted = {run_key(x) for x in targets}
    meta, footer = ranges.footer("runs", cache)
    found = []
    footprints = []
    indices = set()
    for j in range(meta.num_row_groups):
        if not ranges.overlap(meta, j):
            continue
        path = cache / "runs" / f"{j}.json"
        block = json.loads(path.read_text())
        if block["group"] != j or block["footer"] != footer:
            raise ValueError("Wrong cached run metadata")
        for row in block["rows"]:
            item = dict(zip(source.RUN_COLS, row, strict=True))
            if (item["repository"], item["head_sha"], item["path"]) in wanted:
                found.append(item)
        indices.add(block["index"])
        footprints.append({k: block[k] for k in ("group", "ranges")})
    if len(indices) != 1:
        raise ValueError("Mixed run projections")
    return {"footer": footer, "groups": footprints}, found


def unique_suites(rows):
    available = defaultdict(set)
    for r in rows:
        if permission(r) and type(r["check_suite_id"]) is int:
            available[r["check_suite_id"]].add(r["id"])
    return {i for i, hits in available.items() if len(hits) == 1}


def by_name(rows):
    index = defaultdict(list)
    for r in rows:
        parent = r["check_suite_id"] if "check_suite_id" in r else r["job_id"]
        if r["name_hash"]:
            index[parent, r["name_hash"]].append(r)
    return index


def chosen_jobs(targets, runs, jobs):
    valid = unique_suites(runs)
    runmap = defaultdict(list)
    for r in runs:
        if permission(r) and r["check_suite_id"] in valid:
            runmap[r["repository"], r["head_sha"], r["path"]].append(r["check_suite_id"])
    possible = by_name(jobs)
    selected = set()
    for t in targets:
        for parent in runmap[run_key(t)]:
            group = possible[parent, t["literal_job_name"]]
            if len(group) == 1:
                selected.add(group[0]["id"])
    return selected


def reduce_children(label, meta, j, cols, key, values):
    ids, first = ranges.get(label, meta, j, [key])
    if not pc.any(pc.is_in(ids[key], value_set=values)).as_py():
        return [first], []
    table, second = ranges.get(label, meta, j, cols)
    items = source.selected_rows(table, key, values)
    if not items:
        raise ValueError("Index changed between passes")
    for row in items:
        row["name_hash"] = name_id(row.pop("name") or "")
    return [first, second], items


def fetch_children(cache, label, needed):
    cols, key = {
        "jobs": (source.JOB_COLS, "check_suite_id"),
        "steps": (source.STEP_COLS, "job_id"),
    }[label]
    if not all(type(k) is int and k > 0 for k in needed):
        raise ValueError("Unexpected parent id")
    meta, footer = ranges.footer(label, cache)
    ident = source.signature(sorted(needed))
    values = pa.array(sorted(needed), type=pa.int64())
    root = cache / label
    root.mkdir(exist_ok=True)
    inputs = [j for j in range(meta.num_row_groups) if ranges.hit(meta, j, key, needed)]
    print(label, len(needed), "parents in up to", len(inputs), "groups", flush=True)
    records = []
    footprints = []
    mark = time.monotonic()
    for i, j in enumerate(inputs):
        path = root / f"{j}.json"
        if path.exists():
            block = json.loads(path.read_text())
            if (block["group"], block["index"], block["footer"]) != (j, ident, footer):
                raise ValueError("Mixed group or selection index")
        else:
            hashes, selected = reduce_children(label, meta, j, cols, key, values)
            block = {
                "group": j,
                "index": ident,
                "footer": footer,
                "ranges": hashes,
                "rows": selected,
            }
            ranges.save(path, block)
            if selected or (i + 1) % 10 == 0:
                print(
                    label,
                    i + 1,
                    "of",
                    len(inputs),
                    "group",
                    j,
                    "records",
                    len(selected),
                    round(time.monotonic() - mark, 1),
                    flush=True,
                )
        footprints.append({k: block[k] for k in ("group", "ranges")})
        records.extend(block["rows"])
    return {"footer": footer, "groups": footprints}, records


def run_view(r):
    return r["repository"], r["head_sha"], r["path"]


def first_runs(runs):
    allowed = unique_suites(runs)
    return [r for r in runs if permission(r) and r["check_suite_id"] in allowed]


def pull(root, targets):
    a, runs = runs_from_cache(root, targets)
    b, jobs = fetch_children(root, "jobs", unique_suites(runs))
    c, steps = fetch_children(root, "steps", chosen_jobs(targets, runs, jobs))
    return {
        "runs": runs,
        "jobs": jobs,
        "steps": steps,
        "requests": {"runs": a, "jobs": b, "steps": c},
    }


def observed(job, step, t):
    """Inside the outer limit and beyond the prior inner one, with two-second margins."""
    # GHARuns stores REST-style run values in lower case and the
    # GraphQL job/step enums in upper case. Check both exact encodings.
    if any(
        r["status"] not in ("completed", "COMPLETED")
        or r["conclusion"] not in ("success", "SUCCESS")
        for r in (job, step)
    ):
        return None
    try:
        a, b, c, d = (
            ts(r[k])
            for r, k in [
                (job, "started_at"),
                (step, "started_at"),
                (step, "completed_at"),
                (job, "completed_at"),
            ]
        )
    except (ValueError, TypeError, OverflowError):
        return None
    if None in (a, b, c, d) or not 0 <= a <= b <= c <= d:
        return None
    eligible = t["kind"] in ("increase", "remove")
    excess = None if t["old"] is None else (c - b) - 60 * t["old"]
    margin = 60 * t["outer"] - (d - a)
    return {
        "job_id": job["id"],
        "number": step["step_number"],
        "job_s": d - a,
        "step_s": c - b,
        "beyond_s": excess,
        "inside_s": margin,
        "witness": eligible and excess >= 2 and margin >= 2,
    }


STAGES = ("edited", "revision", "push", "suite", "unique_job", "unique_step", "timed", "witness")


def classify(targets, projection):
    runs, jobs, steps = (projection[k] for k in ("runs", "jobs", "steps"))
    available = defaultdict(list)
    valid = unique_suites(runs)
    for r in runs:
        available[run_view(r)].append(r)
    j, s = by_name(jobs), by_name(steps)
    classified = []
    for t in targets:
        stages = {"edited"}
        records = []
        for run in available[run_key(t)]:
            stages.add("revision")
            if not permission(run):
                continue
            stages.add("push")
            parent = run["check_suite_id"]
            if parent not in valid:
                continue
            stages.add("suite")
            possible = j.get((parent, t["literal_job_name"]), [])
            if len(possible) != 1:
                continue
            job = possible[0]
            stages.add("unique_job")
            match = s.get((job["id"], t["step"]), [])
            if len(match) != 1:
                continue
            stages.add("unique_step")
            measurement = observed(job, match[0], t)
            if measurement is None:
                continue
            stages.add("timed")
            if measurement["witness"]:
                stages.add("witness")
            records.append({"run_id": run["id"], **measurement})
        classified.append({**t, "last": STAGES[len(stages) - 1], "records": records})
    return classified


def tally(rows):
    obs = [o for t in rows for o in t["records"]]
    return {
        "funnel": {
            k: sum(STAGES.index(r["last"]) >= i for r in rows) for i, k in enumerate(STAGES)
        },
        "repositories": len({r["repo"] for r in rows}),
        "commit_files": len({run_key(r) for r in rows}),
        "edits": dict(Counter(r["kind"] for r in rows)),
        "static_names": sum(bool(r["literal_job_name"] and r["step"]) for r in rows),
        "timings": len(obs),
        "executions": len({o["run_id"] for o in obs}),
        "witness_timings": sum(o["witness"] for o in obs),
    }


def validate(targets, projection):
    """Check referential integrity in the projection, independently of timing verdicts."""
    for label, fields, columns in (
        ("runs", ("id",), source.RUN_COLS),
        ("jobs", ("id",), source.JOB_COLS),
        ("steps", ("job_id", "step_number"), source.STEP_COLS),
    ):
        rows = projection[label]
        expected = set(columns)
        if "name" in expected:
            expected.remove("name")
            expected.add("name_hash")
        if any(set(row) != expected for row in rows):
            raise ValueError("Unexpected columns")
        keys = {tuple(row[k] for k in fields) for row in rows}
        if len(keys) != len(rows):
            raise ValueError(f"Duplicate {label} identifiers")
        groups = projection["requests"][label]
        ids = [p["group"] for p in groups["groups"]]
        if ids != sorted(set(ids)):
            raise ValueError("Repeated group read")
        spans = [groups["footer"], *(h for p in groups["groups"] for h in p["ranges"])]
        if not all(
            0 <= h["first"] < h["end"] <= ranges.SIZES[label]
            and history.BLOB.fullmatch(h["sha256"])
            for h in spans
        ):
            raise ValueError("Bad request proof")
    wanted = {run_key(x) for x in targets}
    runs = projection["runs"]
    jobs = projection["jobs"]
    steps = projection["steps"]
    suites = unique_suites(runs)
    job_ids = chosen_jobs(targets, runs, jobs)
    if any(
        run_view(r) not in wanted or not ranges.BEGIN <= r["run_started_at"] < ranges.END
        for r in runs
    ):
        raise ValueError("Unrelated revision")
    if any(j["check_suite_id"] not in suites for j in jobs):
        raise ValueError("Unrelated job")
    if any(s["job_id"] not in job_ids for s in steps):
        raise ValueError("Unrelated step")


def analyze(targets, projection):
    validate(targets, projection)
    changed = classify(targets, projection)
    if len({source.signature(row) for row in targets}) != len(targets):
        raise ValueError("Duplicate edits")
    summary = {}
    for sample in ("strict", "weak"):
        selected = [r for r in changed if r["type"] == sample]
        relaxed = [r for r in selected if r["kind"] in ("increase", "remove")]
        summary[sample] = {"all": tally(selected), "relaxed": tally(relaxed)}
    permitted = [r for r in projection["runs"] if permission(r)]
    eligible = first_runs(projection["runs"])
    sizes = {}
    for label in ranges.SIZES:
        blocks = projection["requests"][label]["groups"]
        sizes[label] = {
            "groups": len(blocks),
            "retained": len(projection[label]),
            "requested_bytes": sum(h["end"] - h["first"] for g in blocks for h in g["ranges"]),
        }
    return {
        "gh_payload": source.signature(projection),
        "history_cases": source.signature(targets),
        "push_runs": len(permitted),
        "usable_suites": len(eligible),
        "reads": sizes,
        "samples": summary,
    }, changed


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--history", type=Path, default=Path("results/workflow-history"))
    p.add_argument("--out", type=Path, default=Path("runs/observed-timeouts"))
    p.add_argument("--cache", type=Path, default=Path("data/ghruns"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    targets = cases(args.history)
    path = args.out
    measurements = path / "projection.jsonl.gz"
    if args.verify:
        (projection,) = history.read(measurements)
    else:
        projection = pull(args.cache, targets)
    study, rows = analyze(targets, projection)
    if args.verify:
        if study != json.loads((path / "study.json").read_text()) or rows != history.read(
            path / "edits.jsonl.gz"
        ):
            raise ValueError("Execution matching changed")
    else:
        path.mkdir(exist_ok=True, parents=True)
        history.write(measurements, [projection])
        history.write(path / "edits.jsonl.gz", rows)
        (path / "study.json").write_text(json.dumps(study, indent=2, sort_keys=True) + "\n")
    print(json.dumps(study, sort_keys=True))


if __name__ == "__main__":
    main()
