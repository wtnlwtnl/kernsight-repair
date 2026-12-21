"""Join prior review reports to public Git history without retaining comment bodies."""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import requests

from net import Cache, put, stamp
from panel import HEX, LINK, parse_status
from perf import collect, comparison, path_key
from records import DIMS, ROOT, Reader, check, rows, service_flag
from release import status
from score import write
from verify_commits import unrolled

HEADER = re.compile(r"Finished benchmarking commit \((" + HEX + r")\)")
BASE = ROOT / "tries"


def scan(root, reader, valid=None):
    if valid is None:
        valid = {int(row["event"]) for row in rows(ROOT / "results/cohort.csv") if int(row["d"])}
    probes, reports = [], []
    for n in sorted(valid):
        event = reader.events[n]
        for member, item in reader.members[n].items():
            sha = item["version"]
            head = ""
            if sha:
                info = json.loads((root / "objects" / (sha + ".json")).read_bytes())
                check(
                    sha == info["oid"] and info["parents"]["nodes"][0]["oid"] == event["base"],
                    "member",
                )
                parents = info["parents"]
                head = parents["nodes"][1]["oid"] if parents["totalCount"] == 2 else ""
            key = dict(event=n, member=member)
            rec = json.loads((root / "members" / f"{member}.json").read_bytes())
            matches = 0
            for note in rec["notifications"]:
                if note["createdAt"] >= event["merged"]:
                    continue
                body = note["body"].strip()
                header = HEADER.search(body)
                if not header:
                    continue
                matches += 1
                urls = {(u, v) for u, v in LINK.findall(body) if v == header[1]}
                check(len(urls) == 1, f"inspect report {member}, {note['databaseId']}")
                old, trial = urls.pop()
                reports.append(
                    dict(
                        **key,
                        comment=note["databaseId"],
                        created=note["createdAt"],
                        prior_base=old,
                        prior_version=trial,
                        overall=parse_status(body),
                    )
                )
            probes.append(
                dict(
                    **key,
                    reference=event["base"],
                    version=sha,
                    head=head,
                    files=item["actual_files"],
                    added=item["actual_added"],
                    deleted=item["actual_deleted"],
                    reports=matches,
                )
            )
    return probes, reports


def objects(root, versions, offline):
    folder = root / "objects"
    absent = [s for s in sorted(versions) if not (folder / f"{s}.json").is_file()]
    if absent and not offline:
        session = requests.Session()
        token = os.getenv("GH_TOKEN") or os.environ["GITHUB_TOKEN"]
        session.headers.update(
            {"Authorization": "Bearer " + token, "User-Agent": "kernsight-rollups/1.0"}
        )
        for i in range(0, len(absent), 12):
            block = absent[i : i + 12]
            result = unrolled(session, block)
            for s in block:
                value = result["k" + s]
                if not value:
                    put(root / f"try-absent/{s}.json", dict(sha=s, fetched=stamp()))
                    continue
                check(value["oid"] == s, "GitHub version")
                put(folder / f"{s}.json", dict(**value, fetched=stamp()))
            print("parents", i + len(block), "/", len(absent), flush=True)
    history = {}
    for s in sorted(versions):
        path = folder / f"{s}.json"
        if path.is_file():
            history[s] = json.loads(path.read_bytes())
        else:
            check((root / f"try-absent/{s}.json").is_file(), "missing Git metadata")
    return history


def joined(probes, reports, history):
    lookup = {(r["event"], r["member"]): r for r in probes}
    seen = set()
    eligible = defaultdict(list)
    out = []
    for r in sorted(reports, key=lambda r: (r["event"], r["member"], r["created"], r["comment"])):
        key = r["event"], r["member"]
        old = r["prior_base"]
        version = r["prior_version"]
        match = lookup[key]
        commit = history.get(version, {})
        parents = commit.get("parents", {})
        oids = [p["oid"] for p in parents.get("nodes", [])]
        head = oids[1] if parents.get("totalCount") == 2 else ""
        stats = [commit.get(i) for i in ("changedFilesIfAvailable", "additions", "deletions")]
        ident = (*key, old, version)
        if ident in seen:
            reason = "duplicate"
        elif not commit:
            reason = "absent"
        elif not match["version"]:
            reason = "missing_probe_commit"
        elif not match["head"] or not head:
            reason = "not_two_parents"
        elif oids[0] != old:
            reason = "reference_disagrees"
        elif match["head"] != head:
            reason = "other_revision"
        elif match["reference"] == old:
            reason = "same_parent"
        elif any(
            v is None or str(v) != match[k] for k, v in zip(("files", "added", "deleted"), stats)
        ):
            reason = "diffstat"
        else:
            reason = "eligible"
        seen.add(ident)
        row = dict(
            **r,
            first=oids[0] if oids else "",
            head=head,
            files=stats[0],
            added=stats[1],
            deleted=stats[2],
            reason=reason,
            selected=0,
        )
        if reason == "eligible":
            eligible[key].append(row)
        out.append(row)
    for choices in eligible.values():
        choices[-1]["selected"] = 1
    return out


def export(root, reader, selected):
    client = Cache(root, offline=True)
    desired = defaultdict(set)
    for e in reader.cohort():
        desired[e.pr].update(e.flags())

    def dims(row):
        return tuple(row[k] for k in DIMS)

    lookup = {dims(row): c for c, row in reader.cells.items()}
    sources, values = [], []
    for r in selected:
        n, m = r["event"], r["member"]
        a, b = r["prior_base"], r["prior_version"]
        flags = desired[n]
        common = dict(event=n, member=m, comment=r["comment"], reference=a, version=b)
        info = dict(
            service_pr="",
            kind="",
            date="",
            contiguous="",
            new_errors="",
            flags=len(flags),
            observed=0,
            fetched="",
            sha256="",
        )
        if not (root / path_key(a, b)).is_file():
            check((root / "errors" / (path_key(a, b) + ".json")).exists(), "unattempted comparison")
            sources.append(dict(**common, **info, status="unavailable"))
            continue
        data, meta = comparison(client, a, b)
        after = data["b"]
        verdict = status(n, dict(verified_parent_and_title=True), m, data)
        if verdict == "ok" and datetime.fromisoformat(after["date"]) >= datetime.fromisoformat(
            reader.events[n]["merged"]
        ):
            verdict = "version_after_merge"
        info.update(
            service_pr=after["pr"],
            kind=after["type"],
            date=after["date"],
            contiguous=int(data["is_contiguous"]),
            new_errors=len(data["new_errors"]),
            fetched=meta["fetched"],
            sha256=meta["sha256"],
        )
        if verdict == "ok":
            used = set()
            for row in sorted(data["compile_comparisons"], key=dims):
                k = lookup.get(dims(row))
                if k not in flags:
                    continue
                check(k not in used, "duplicate cell")
                used.add(k)
                c = row["comparison"]
                p, q = c["statistics"]
                t = c["significance_threshold"]
                check(
                    int(p) == p > 0
                    and int(q) == q > 0
                    and t >= 0
                    and service_flag(p, q, t) == bool(c["is_relevant"]),
                    "unexpected values",
                )
                values.append(
                    dict(
                        event=n,
                        member=m,
                        cell=k,
                        base=int(p),
                        value=int(q),
                        relevant=int(c["is_relevant"]),
                        barrier=repr(t),
                    )
                )
            info["observed"] = len(used)
        sources.append(dict(**common, **info, status=verdict))
    return sources, values


def acquire(root, dest, offline, *, reader=None, valid=None):
    if reader is None:
        reader = Reader()
    probes, reports = scan(root, reader, valid)
    versions = {r["prior_version"] for r in reports}
    print(len(probes), "members", len(reports), "reports", len(versions), "versions", flush=True)
    links = joined(probes, reports, objects(root, versions, offline))
    selected = [r for r in links if r["selected"]]
    print(Counter(q["reason"] for q in links), len(selected), "selected", flush=True)
    if not offline:
        collect(
            Cache(root),
            [(r["event"], r["member"], r["prior_base"], r["prior_version"]) for r in selected],
        )
    sources, values = export(root, reader, selected)
    print(Counter(r["status"] for r in sources), len(values), "common keys")
    for name, table in dict(
        members=probes, reports=links, sources=sources, measurements=values
    ).items():
        write(dest / (name + ".csv"), table)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("--output", type=Path, default=BASE)
    p.add_argument("--offline", action="store_true")
    a = p.parse_args()
    acquire(a.cache, a.output, a.offline)
