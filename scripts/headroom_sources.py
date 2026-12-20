"""Find nested limits in version-matched pushes without using any job or step outcomes."""

from __future__ import annotations

import argparse
import gzip
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

import ghrun_collect as collect
import ghrun_panel as panel
import ghrun_ranges as ranges
import workflow_history as wh
import workflow_syntax as syntax


def cached_runs(cache, expected):
    meta, footer = ranges.footer("runs", cache)
    rows = []
    checks = []
    for j in range(meta.num_row_groups):
        if not ranges.overlap(meta, j):
            continue
        data = json.loads((cache / "runs" / f"{j}.json").read_bytes())
        if data["index"] != expected or data["footer"] != footer or data["group"] != j:
            raise ValueError("Mixed run selection index")
        checks.append([j, data["ranges"]])
        rows.extend(dict(zip(collect.RUN_COLS, r, strict=True)) for r in data["rows"])
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Repeated run ID")
    return rows, {
        "footer": footer,
        "index": expected,
        "ranges": checks,
        "projection": collect.signature(rows),
    }


def linkable(rows):
    keys = defaultdict(set)
    blobs = defaultdict(set)
    for repo, sha, day, name, before, new, old, kind, _, _ in rows:
        if not (kind in ("M", "R") and old != new and 1769904000 <= int(day) < 1774569600):
            continue
        if not (
            wh.FILE.fullmatch(name)
            and wh.FILE.fullmatch(before)
            and wh.BLOB.fullmatch(new)
            and wh.BLOB.fullmatch(old)
        ):
            continue
        keys[sha].add((repo, name))
        blobs[repo, sha, name].add(new)
    return collect.signature([(k, sorted(v)) for k, v in sorted(keys.items())]), blobs


def descriptors(raw):
    """Count explicit names including possible collisions with unbounded siblings."""
    doc = syntax.safe_capture(raw)
    if doc is None:
        return None
    if not doc.jobs:
        return []
    tree = syntax.yaml.compose(raw.decode("utf-8-sig"), Loader=syntax.LOADER)
    old = syntax.old
    names = []
    for k, node in old.mapping(old.mapping(tree)["jobs"]).items():
        try:
            spec = old.mapping(node)
        except old.Unsupported:
            continue
        name = old.identity(spec, "name") if "name" in spec else k
        names.append(syntax.name_id(name))
    used = Counter(names)
    result = []
    for key, job in doc.jobs.items():
        if not 1 <= job.limit <= 360:
            continue
        entries = []
        seen = Counter(s.name for s in job.steps)
        for i, s in enumerate(job.steps):
            if type(s.limit) is int and 0 < s.limit < job.limit:
                entries.append([i, s.name if s.name and seen[s.name] == 1 else "", s.limit])
        if entries:
            result.append(
                {
                    "job": key,
                    "outer": job.limit,
                    "literal_job_name": job.name if job.name and used[job.name] == 1 else "",
                    "nested": entries,
                }
            )
    return result


def inspect(base, keep):
    found = {}
    t = time.monotonic()
    for i, (digest, data) in enumerate(wh.contents(base / "workflows.tar.gz"), 1):
        if i % 500000 == 0:
            print("files", i, len(found), round(time.monotonic() - t, 2), flush=True)
        if digest not in keep:
            continue
        if digest in found:
            raise ValueError("Repeated snapshot")
        if data is None:
            state, jobs = "oversize", []
        elif b"timeout-minutes" not in data:
            state, jobs = "no_keyword", []
        else:
            jobs = descriptors(data)
            state = "unsupported" if jobs is None else "nested" if jobs else "no_nested"
        found[digest] = (state, jobs or [])
    return found


def combine(runs, blobs, sources):
    totals = Counter(exact=len(runs), completed_push=sum(panel.permission(r) for r in runs))
    out = []
    for run in panel.first_runs(runs):
        totals["suite"] += 1
        key = panel.run_view(run)
        options = blobs[key]
        if not options:
            raise ValueError("Run lost exact revision")
        if len(options) > 1:
            totals["ambiguous"] += 1
            continue
        blob = next(iter(options))
        state, jobs = sources.get(bytes.fromhex(blob), ("unavailable", []))
        totals[state] += 1
        if not jobs:
            continue
        record = {k: v for k, v in run.items() if k != "conclusion"}
        out.append({"run": record, "blob": blob, "jobs": jobs})
    return dict(totals), out


def select(base, cache):
    start = time.monotonic()
    inputs = {name: wh.check_file(base, name) for name in wh.ARCHIVE}
    index, blobs = linkable(wh.records(base / "workflows.csv.gz"))
    runs, provenance = cached_runs(cache, index)
    keep = {bytes.fromhex(b) for r in panel.first_runs(runs) for b in blobs[panel.run_view(r)]}
    print(
        "exact",
        len(runs),
        "candidate files",
        len(keep),
        round(time.monotonic() - start, 1),
        flush=True,
    )
    sources = inspect(base, keep)
    funnel, selected = combine(runs, blobs, sources)
    return {"history": inputs, "runs": provenance, "funnel": funnel, "cohort": selected}


def read(file):
    return json.loads(gzip.decompress(file.read_bytes()))


def write(file, contents):
    file.parent.mkdir(exist_ok=True, parents=True)
    with file.open("xb") as f:
        f.write(
            gzip.compress(json.dumps(contents, sort_keys=True, allow_nan=False).encode(), mtime=0)
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data/workflows"))
    cli.add_argument("--cache", type=Path, default=Path("data/ghruns"))
    cli.add_argument("--out", type=Path, default=Path("runs/headroom"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    path = args.out / "sources.json.gz"
    result = select(args.data, args.cache)
    if args.verify:
        if result != read(path):
            raise ValueError("Workflow snapshots changed")
    else:
        write(path, result)
    print(result["funnel"])
