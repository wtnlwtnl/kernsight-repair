"""Trace the same job across linked versions of public workflow files, without running them.

Data: G. Cardoen, Zenodo 20340547 (2026-05-22), CC BY 4.0. See docs/workflow-history.md.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import re
import tarfile
import time
import zlib
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

import ci_timeouts as small
import workflow_syntax as syntax

ARCHIVE = {
    "workflows.csv.gz": (311321568, "b557752520849d50a99d3750a8f62b68"),
    "workflows.tar.gz": (1438439540, "6b1f38ba8327734f8d155f25e3011507"),
}
FILE = re.compile(r"\.github/workflows/[^/]+\.ya?ml", re.IGNORECASE)
BLOB = re.compile(r"[0-9a-f]{64}")
REV = re.compile(r"[0-9a-f]{40}")
PROJECTS = {x.casefold() for x in small.PROJECTS}
HEADER = (
    "repository",
    "commit_hash",
    "author_name",
    "author_email",
    "committer_name",
    "committer_email",
    "committed_date",
    "authored_date",
    "file_path",
    "previous_file_path",
    "file_hash",
    "previous_file_hash",
    "git_change_type",
    "valid_yaml",
    "probably_workflow",
    "valid_workflow",
    "uid",
)
STATS = ("all", "schema", "project", "overlap")


def check_file(base, name):
    path = base / name
    size, checksum = ARCHIVE[name]
    md5 = hashlib.md5(usedforsecurity=False)
    sha = hashlib.sha256()
    if path.stat().st_size != size:
        raise ValueError(f"Unexpected archive size for {name}")
    with path.open("rb") as f:
        for buf in iter(lambda: f.read(1 << 20), b""):
            md5.update(buf)
            sha.update(buf)
    if md5.hexdigest() != checksum:
        raise ValueError(f"Unexpected publisher checksum for {name}")
    return sha.hexdigest()


def contents(path):
    # Stream members as bytes only. Avoid a list of several million TarInfo objects.
    with tarfile.open(path, "r|gz", bufsize=64 << 10) as archive:
        for member in archive:
            archive.members.clear()
            if member.isdir():
                continue
            name = member.name.removeprefix("workflows/")
            if not member.isfile() or not BLOB.fullmatch(name):
                raise ValueError("Unexpected workflow member")
            if member.size > syntax.MAX_BYTES:
                yield bytes.fromhex(name), None
                continue
            raw = archive.extractfile(member).read()
            if syntax.digest(raw) != name:
                raise ValueError("Content hash mismatch")
            yield bytes.fromhex(name), raw


def index(path, start):
    files = {}
    stats = Counter()
    for i, (key, raw) in enumerate(contents(path), 1):
        if key in files:
            raise ValueError("Repeated blob")
        if raw is None:
            stats["oversize"] += 1
            files[key] = None
        elif b"timeout-minutes" in raw:
            files[key] = zlib.compress(raw, 1)
            stats["keyword"] += 1
        else:
            files[key] = b""
            stats["without"] += 1
        if i % 250000 == 0:
            print("members", i, stats["keyword"], round(time.monotonic() - start, 1), flush=True)
    return files, stats


def records(path):
    csv.field_size_limit(1 << 24)
    with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, strict=True)
        if tuple(next(reader)) != HEADER:
            raise ValueError("Unexpected schema")
        for row in reader:
            if len(row) != len(HEADER):
                raise ValueError("Incomplete history row")
            # Skip author and committer fields without retaining their values.
            yield (row[0], row[1], row[6], *row[8:13], row[15], row[16])


def categories(repo, day, schema):
    selected = ["all"]
    if schema:
        selected.append("schema")
    if repo.casefold() in PROJECTS:
        selected.append("project")
    if "2026-02-01" <= day <= "2026-03-26":
        selected.append("overlap")
    return selected


def link_info(repo, revision, stamp, path, previous, current, older, change, schema, uid):
    if not REV.fullmatch(revision) or schema not in ("True", "False", ""):
        raise ValueError("Unexpected revision or schema flag")
    return {
        "repo": repo,
        "commit": revision,
        "date": datetime.fromtimestamp(int(stamp), timezone.utc).date().isoformat(),
        "file": path,
        "previous": previous,
        "blob": current,
        "old": older,
        "type": change,
        "workflow": syntax.name_id(uid),
        "schema": schema == "True",
    }


def match_files(info, left, right, summary):
    """One ledger entry per weak or strong job-pair match. Count all eligible denominators."""
    overlap = sorted(set(left.jobs) & set(right.jobs))
    summary["common_keys"] += len(overlap)
    for key in overlap:
        first, last = left.jobs[key], right.jobs[key]
        if first.limit != last.limit:
            summary["different_outer"] += 1
            continue
        summary["eligible"] += 1
        if first.skeleton == last.skeleton:
            summary["same_skeleton"] += 1
        if any(type(x.limit) is int and x.limit < first.limit for x in first.steps + last.steps):
            summary["nested"] += 1
        exact, loose = syntax.compare(first, last)
        if not exact and not loose:
            continue
        byte_equal = left.reduced == right.reduced
        summary["strict"] += int(bool(exact))
        summary["weak"] += int(bool(loose))
        summary["byte"] += int(bool(exact) and byte_equal)
        signature = None
        if exact:
            signature = small.digest(
                [first.skeleton, [v.limit for v in first.steps], [v.limit for v in last.steps]]
            )
        yield {
            **info,
            "job": key,
            "literal_job_name": last.name,
            "outer": first.limit,
            "strict": exact,
            "weak": loose,
            "weak_names": [
                s.name if s.name == t.name else ""
                for i, j, *_ in loose
                for s, t in [(first.steps[i], last.steps[j])]
            ],
            "pattern": signature,
            "byte_equal": byte_equal,
        }


def link(path, files, start):
    seen = set()
    supply = Counter()
    units = defaultdict(Counter)
    unique = set()
    ledger = []
    snapshots = Counter()
    parsed = set()

    @lru_cache(maxsize=8192)
    def extract(key):
        item = syntax.safe_capture(zlib.decompress(files[key]))
        if key not in parsed:
            parsed.add(key)
            snapshots["parsed" if item is not None else "unsupported"] += 1
            if item is not None:
                snapshots["jobs_with_limit"] += len(item.jobs)
        return item

    for i, row in enumerate(records(path), 1):
        if i % 500000 == 0:
            print(
                "links", i, len(parsed), len(ledger), round(time.monotonic() - start, 1), flush=True
            )
        repo, commit, _stamp, name, before, new, old, kind, _schema, _uid = row
        supply[kind] += 1
        key = units[(repo, "all")]
        key["versions"] += 1
        if kind not in ("M", "R"):
            continue
        if not BLOB.fullmatch(new) or not BLOB.fullmatch(old):
            key["absent_hash"] += 1
            continue
        if new == old:
            key["identical"] += 1
            continue
        if not FILE.fullmatch(name) or not FILE.fullmatch(before):
            key["other_path"] += 1
            continue
        identity = hashlib.sha256(
            f"{repo}\x00{commit}\x00{name}\x00{new}\x00{old}".encode()
        ).digest()
        if identity in seen:
            key["duplicate"] += 1
            continue
        seen.add(identity)
        key["different"] += 1
        a, b = bytes.fromhex(old), bytes.fromhex(new)
        if a not in files or b not in files:
            key["unavailable"] += 1
            continue
        if files[a] is None or files[b] is None:
            key["oversize"] += 1
            continue
        if not files[a] or not files[b]:
            continue
        key["keyword"] += 1
        x, y = extract(a), extract(b)
        if x is None or y is None:
            key["unparsed"] += 1
            continue
        info = link_info(*row)
        sample = Counter(paired_files=1)
        matches = list(match_files(info, x, y, sample))
        if sample["eligible"]:
            sample["eligible_files"] += 1
        if sample["strict"]:
            sample["strict_files"] += 1
        for code in categories(repo, info["date"], info["schema"]):
            units[repo, code].update(sample)
        for v in (x, y):
            for job in v.jobs:
                unique.add((info["workflow"], job))
        ledger.extend(matches)
    extract.cache_clear()
    denominators = [
        {"repo": r, "stratum": s, **{k: v for k, v in sorted(c.items()) if v}}
        for (r, s), c in sorted(units.items())
    ]
    return (
        {
            "types": dict(supply),
            "versions": sum(supply.values()),
            "blobs_examined": dict(snapshots),
            "workflow_job_keys": len(unique),
        },
        denominators,
        ledger,
    )


def verify_event(r):
    if (
        not REV.fullmatch(r["commit"])
        or not BLOB.fullmatch(r["blob"])
        or not BLOB.fullmatch(r["old"])
        or r["old"] == r["blob"]
        or not BLOB.fullmatch(r["job"])
        or not FILE.fullmatch(r["file"])
        or not FILE.fullmatch(r["previous"])
        or r["type"] not in ("M", "R")
        or type(r["byte_equal"]) is not bool
        or type(r["schema"]) is not bool
        or type(r["outer"]) is not int
        or r["outer"] <= 0
        or not (r["strict"] or r["weak"])
    ):
        raise ValueError("Invalid ledger entry")
    date.fromisoformat(r["date"])
    for i, d, x, y, name in r["strict"]:
        if (
            i < 0
            or syntax.change(x, y, r["outer"]) != d
            or d not in syntax.KINDS
            or name
            and not BLOB.fullmatch(name)
        ):
            raise ValueError("Invalid isolated edit")
    if r["strict"] and not BLOB.fullmatch(r["pattern"]):
        raise ValueError("Missing pattern")
    if len(r["weak_names"]) != len(r["weak"]) or any(
        name and not BLOB.fullmatch(name) for name in r["weak_names"]
    ):
        raise ValueError("Weak step name mismatch")
    for i, j, d, x, y in r["weak"]:
        if i < 0 or j < 0 or syntax.change(x, y, r["outer"]) != d or d not in syntax.KINDS:
            raise ValueError("Invalid step edit")


def group(entries):
    return {
        "jobs": len(entries),
        "repositories": len({e["repo"] for e in entries}),
        "revisions": len({(e["repo"], e["commit"]) for e in entries}),
        "distinct_sha": len({e["commit"] for e in entries}),
        "workflows": len({e["workflow"] for e in entries}),
        "workflow_jobs": len({(e["workflow"], e["job"]) for e in entries}),
        "patterns": len({e["pattern"] for e in entries if e["pattern"]}),
    }


def summarize(units, ledger):
    seen = set()
    for r in ledger:
        verify_event(r)
        ident = tuple(r[k] for k in ("repo", "commit", "file", "old", "blob", "job"))
        if ident in seen:
            raise ValueError("Duplicate job transition")
        seen.add(ident)
    results = {}
    for code in STATS:
        counts = Counter()
        tally = Counter()
        subset = [v for v in units if v["stratum"] == code]
        for entry in subset:
            counts.update({k: v for k, v in entry.items() if k not in ("repo", "stratum")})
        selected = [v for v in ledger if code in categories(v["repo"], v["date"], v["schema"])]
        primary = [x for x in selected if x["strict"]]
        weak = [x for x in selected if x["weak"]]
        strict = [x for x in primary if x["byte_equal"]]
        for x in primary:
            tally.update(y[1] for y in x["strict"])
        if (
            len(primary) != counts["strict"]
            or len(weak) != counts["weak"]
            or len(strict) != counts["byte"]
            or counts["eligible"] != counts["common_keys"] - counts["different_outer"]
            or not len(primary) <= counts["same_skeleton"] <= counts["eligible"]
            or not len(primary) <= counts["nested"] <= counts["eligible"]
        ):
            raise ArithmeticError("Inconsistent denominators")
        results[code] = {
            "repositories": len(subset),
            "eligible_repositories": sum(x.get("eligible", 0) > 0 for x in subset),
            "totals": dict(counts),
            "primary": group(primary),
            "same_file": group(strict),
            "weak": group(weak),
            "both": sum(bool(x["weak"]) for x in primary),
            "directions": dict(tally),
            "many_steps": sum(len(x["strict"]) > 1 for x in primary),
            "switches": group(
                [x for x in primary if any(v[1] in ("add", "remove") for v in x["strict"])]
            ),
        }
    ordered = sorted(
        [x for x in ledger if x["schema"] and x["byte_equal"] and x["strict"]],
        key=lambda x: (x["repo"], x["commit"], x["file"], x["job"]),
    )
    examples = {}
    for r in ordered:
        for step in r["strict"]:
            examples.setdefault(
                step[1],
                {
                    "url": f"https://github.com/{r['repo']}/commit/{r['commit']}",
                    "file": r["file"],
                    "outer": r["outer"],
                    "step_index": step[0],
                    "before": step[2],
                    "after": step[3],
                    "source_blobs": [r["old"], r["blob"]],
                },
            )
    return {**results, "examples": examples}


def source_summary(base, artifacts):
    start = time.monotonic()
    signatures = {n: check_file(base, n) for n in ARCHIVE}
    print("files verified", flush=True)
    files, stats = index(base / "workflows.tar.gz", start)
    print("members complete", len(files), stats, round(time.monotonic() - start, 1), flush=True)
    meta, den, entries = link(base / "workflows.csv.gz", files, start)
    audit = summarize(den, entries)
    for sample in audit["examples"].values():
        for key in sample["source_blobs"]:
            raw = zlib.decompress(files[bytes.fromhex(key)])
            if syntax.digest(raw) != key:
                raise ValueError("Unexpected example blob")
            if artifacts:
                artifacts.mkdir(parents=True, exist_ok=True)
                (artifacts / key).write_bytes(raw)
    return {"blobs": dict(stats), "sha256": signatures, **meta}, den, entries, audit


def write(path, data):
    with path.open("xb") as dest, gzip.GzipFile(fileobj=dest, mode="wb", mtime=0) as f:
        for r in data:
            f.write(
                (
                    json.dumps(r, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
                ).encode()
            )


def read(path):
    with gzip.open(path, "rt") as src:
        return list(map(json.loads, src))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/workflow-history"))
    cli.add_argument("--data", type=Path, help="Recompute from both original archives")
    cli.add_argument(
        "--examples", type=Path, help="Local copies of the four selected pairs for manual checks"
    )
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if not args.verify and not args.data:
        cli.error("Provide --data for a new run or --verify for an offline recount")
    den = args.out / "denominators.jsonl.gz"
    rows = args.out / "transitions.jsonl.gz"
    study = args.out / "study.json"
    if args.data:
        info, units, ledger, table = source_summary(args.data, args.examples)
    else:
        units, ledger = read(den), read(rows)
        table = summarize(units, ledger)
        info = json.loads(study.read_text())["archive"]
    top = table["all"]["totals"]
    if (
        top["versions"] != info["versions"]
        or top["versions"] != sum(info["types"].values())
        or sum(
            top.get(k, 0)
            for k in ("different", "identical", "absent_hash", "duplicate", "other_path")
        )
        != sum(info["types"][k] for k in ("M", "R"))
    ):
        raise ValueError("Link counts do not balance")
    report = {"archive": info, **table}
    if args.verify:
        if report != json.loads(study.read_text()) or (
            args.data and (units != read(den) or ledger != read(rows))
        ):
            raise ValueError("Changed evidence")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        write(den, units)
        write(rows, ledger)
        with study.open("x") as f:
            json.dump(report, f, sort_keys=True, indent=2, allow_nan=False)
            f.write("\n")
    print("verified counts", table["all"]["primary"])


if __name__ == "__main__":
    main()
