"""Project cached public records into a compact, author-free numerical archive."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import math
import re
from datetime import datetime
from pathlib import Path

from followups import ACTIONS
from github_events import CUTOFF
from net import Cache, digest
from panel import audit
from perf import DIMS, comparison, path_key

ARCHIVE = Path(__file__).resolve().parents[1] / "archive"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def json_file(path):
    return json.loads(path.read_bytes())


def table(path, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def metadata(root, r, m, pos, staging):
    n = m["pr"]
    f = root / f"members/{n}.json"
    fallback = {
        "files": {"nodes": []},
        "changedFiles": 0,
        "additions": 0,
        "deletions": 0,
        "fetched": "",
    }
    doc = fallback if staging and not f.exists() else json_file(f)
    paths_file = root / f"paths/{n}.json"
    paths = json_file(paths_file) if paths_file.exists() else doc["files"]["nodes"]
    if not staging:
        check(doc["number"] == n, f"member ID mismatch {n}")
        check(len(paths) == doc["changedFiles"], f"missing files {n}")
        check(len({x["path"] for x in paths}) == len(paths), f"duplicate paths {n}")
        check(
            doc["additions"] + doc["deletions"]
            == sum(t["additions"] + t["deletions"] for t in paths),
            f"churn mismatch {n}",
        )
    info = root / f"objects/{m['sha']}.json"
    valid = False
    delta = None
    commit = {}
    if m["sha"] and (not staging or info.is_file()):
        commit = json_file(info)
        title = re.fullmatch(
            r"Unrolled build for #(\d+)(?: in rollup #?(\d+))?", commit["messageHeadline"]
        )
        valid = bool(
            title
            and int(title[1]) == n
            and (not title[2] or int(title[2]) == r["pr"])
            and m["sha"] == commit["oid"]
            and commit["parents"]["nodes"][0]["oid"] == r["base"]
        )
        delta = (commit["changedFilesIfAvailable"], commit["additions"], commit["deletions"])
    result = m["result"] or {}

    def count(subdir):
        return sum(x["path"].startswith(subdir) and x["path"].endswith(".rs") for x in paths)

    return dict(
        event=r["pr"],
        position=pos,
        member=n,
        version=m["sha"],
        table_id=m["table"],
        builds=m["n_builds"],
        triage_slot=int(m["requested"]),
        notice_pr=result.get("pr"),
        notice_id=result.get("id"),
        notice_created=result.get("created"),
        files=doc["changedFiles"],
        added=doc["additions"],
        deleted=doc["deletions"],
        compiler_rs=count("compiler/"),
        library_rs=count("library/"),
        tests_only=int(bool(paths) and all(t["path"].startswith("tests/") for t in paths)),
        verified_parent_and_title=int(valid) if m["sha"] else None,
        actual_files=delta[0] if delta else None,
        actual_added=delta[1] if delta else None,
        actual_deleted=delta[2] if delta else None,
        feature_fetch=doc["fetched"],
        git_fetch=commit.get("fetched"),
    )


def status(event, member, current, data):
    b = data["b"]
    expected = "try" if member else "master"
    if b["pr"] != current:
        return "pr-disagrees"
    if not data["is_contiguous"] or b["type"] != expected:
        return "parent-or-type"
    if member and not member["verified_parent_and_title"]:
        return "git-unverified"
    if datetime.fromisoformat(b["date"]) >= datetime.fromisoformat(CUTOFF):
        return "after-cutoff"
    if not data["compile_comparisons"]:
        return "empty"
    return "ok"


class Export:
    def __init__(self, root, staging):
        self.client = Cache(root, offline=True)
        self.cells = {}
        self.variants = []
        self.categories = {}
        self.staging = staging

    def version(self, writer, pr, tag, n, base, sha, member=None, *, role=None, comment=None):
        key = path_key(base, sha)
        if not (self.client.root / key).is_file():
            if self.staging:
                return
            absent = self.client.root / "errors" / (key + ".json")
            check(absent.is_file(), f"never attempted {pr}, {n}, {key}")
            self.variants.append(
                dict(
                    event=pr,
                    variant=n,
                    kind=tag,
                    base=base,
                    version=sha,
                    service_pr=None,
                    version_type=None,
                    version_date=None,
                    contiguous=None,
                    new_errors=None,
                    status="unavailable",
                    n_cells=0,
                    comment=comment,
                    fetched=json_file(absent)["fetched"],
                    sha256=None,
                )
            )
            return
        data, meta = comparison(self.client, base, sha)
        b = data["b"]
        if role in {"try", "abi_try"}:
            member = {"verified_parent_and_title": True}
        verdict = status(pr, member, n, data)
        self.variants.append(
            dict(
                event=pr,
                variant=n,
                kind=tag,
                base=base,
                version=sha,
                service_pr=b["pr"],
                version_type=b["type"],
                version_date=b["date"],
                contiguous=int(data["is_contiguous"]),
                new_errors=len(data["new_errors"]),
                status=verdict,
                n_cells=len(data["compile_comparisons"]),
                comment=comment,
                fetched=meta["fetched"],
                sha256=meta["sha256"],
            )
        )
        names = {t["name"]: t["category"] for t in data["compile_benchmark_metadata"]}
        seen = set()

        def dims(row):
            return tuple(row[j] for j in DIMS)

        for x in sorted(data["compile_comparisons"], key=dims):
            coord = dims(x)
            check(coord not in seen, "duplicate measurement key")
            seen.add(coord)
            c = x["comparison"]
            a, z = c["statistics"]
            t = c["significance_threshold"]
            check(
                int(a) == a > 0 and int(z) == z > 0 and math.isfinite(t) and t >= 0,
                "bad instructions",
            )
            cid = self.cells.setdefault(coord, len(self.cells))
            cat = names.get(coord[0], "unknown")
            check(self.categories.setdefault(cid, cat) == cat, "category changed")
            writer.writerow([pr, n, cid, int(a), int(z), int(c["is_relevant"]), repr(t)])

    def write(self, dest, *, actions=ACTIONS):
        root = self.client.root
        dest.mkdir(exist_ok=True, parents=True)
        rows = list(audit(root, partial=self.staging))
        members = []
        population = []
        details = []
        with (
            (dest / "instructions.csv.gz").open("wb") as raw,
            gzip.GzipFile(filename="", fileobj=raw, mode="wb", compresslevel=6, mtime=0) as gzipfile,
            io.TextIOWrapper(gzipfile, encoding="ascii", newline="") as stream,
        ):
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow("event variant cell base value relevant threshold".split())
            for r in rows:
                pr = r["pr"]
                metadata_gh = json_file(root / f"gh/comments/{pr}-1.json.meta")
                whole = r["whole"] or {}
                population.append(
                    dict(
                        event=pr,
                        merged=r["merged"],
                        size=r["size"],
                        base=r["base"],
                        version=r["sha"],
                        overall=r["status"],
                        comment=whole.get("id"),
                        created=whole.get("created"),
                        updated=whole.get("updated"),
                        tables=len(r["tables"]),
                        commands=len(r["commands"]),
                        panels=len(r["triages"]),
                        fetched=metadata_gh["fetched"],
                    )
                )
                details.append({k: r[k] for k in ["pr", "tables", "triages", "commands"]})
                self.version(writer, pr, "bundle", pr, r["base"], r["sha"], comment=whole.get("id"))
                for i, m in enumerate(r["members"], 1):
                    row = metadata(root, r, m, i, self.staging)
                    members.append(row)
                    if m["result"] or (m["sha"] and m["requested"]):
                        self.version(
                            writer,
                            pr,
                            "member",
                            m["pr"],
                            r["base"],
                            m["sha"],
                            row,
                            comment=row["notice_id"],
                        )
            for name, (pr, comment, start, end) in actions.items():
                self.version(writer, pr, name, pr, start, end, role=name, comment=comment)
        table(dest / "events.csv", population)
        table(dest / "members.csv", members)
        table(dest / "comparisons.csv", self.variants)
        table(
            dest / "cells.csv",
            [
                dict(cell=i, **dict(zip(DIMS, coord, strict=True)), category=self.categories[i])
                for coord, i in self.cells.items()
            ],
        )
        (dest / "sources.jsonl").write_text(
            "".join(json.dumps(x, sort_keys=True) + "\n" for x in details)
        )
        print(
            "merges, members, comparisons, keys",
            len(rows),
            len(members),
            len(self.variants),
            len(self.cells),
        )
        files = sorted(dest.glob("*.csv*")) + [dest / "sources.jsonl"]
        (dest / "SHA256SUMS").write_text(
            "".join(f"{digest(x.read_bytes())}  {x.name}\n" for x in files)
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("--output", type=Path, default=ARCHIVE)
    p.add_argument("--staging", action="store_true", help="inspect a partial private cache")
    args = p.parse_args()
    if args.staging and args.output.resolve() == ARCHIVE:
        p.error("for staging use --output outside the published archive")
    Export(args.cache, args.staging).write(args.output)
