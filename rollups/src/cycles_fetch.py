"""Obtain cycles on the pre-selected complete instruction panels only."""

from __future__ import annotations

import argparse
from pathlib import Path

from net import Cache, digest
from perf import DIMS, collect, comparison, path_key
from records import ARCHIVE, ROOT, Reader, check, rows, service_flag
from score import write

COUNTER = "cycles:u"


def panels(archive, out):
    selected = {int(r["event"]) for r in rows(out / "cohort.csv") if int(r["complete"])}
    for r in rows(archive / "comparisons.csv"):
        if r["kind"] in {"bundle", "member"} and int(r["event"]) in selected:
            check(r["status"] == "ok", "unexpected incomplete event")
            yield int(r["event"]), int(r["variant"]), r["base"], r["version"]


def release(archive, client, out):
    sources = []
    kept = []
    for e in Reader(archive).cohort():
        selected = e.flags()
        if not selected or len(e.common(selected)) != len(selected):
            continue
        keys = {tuple(e.cells[k][d] for d in DIMS): k for k in selected}
        versions = [
            (e.pr, e.row["version"]),
            *((m.number, r["version"]) for m, r in zip(e.meta, reader_rows(e, archive))),
        ]
        for pr, sha in versions:
            key = path_key(e.row["base"], sha, COUNTER)
            info = dict(event=e.pr, variant=pr, base=e.row["base"], version=sha)
            if not (client.root / key).exists():
                check((client.root / "errors" / (key + ".json")).exists(), "never attempted")
                sources.append(
                    dict(**info, status="unavailable", n=0, kept=0, fetched=None, sha256=None)
                )
                continue
            data, meta = comparison(client, e.row["base"], sha, COUNTER)
            check(
                data["b"]["pr"] == pr
                and data["is_contiguous"]
                and data["b"]["type"] == ("master" if pr == e.pr else "try"),
                "cycle version",
            )
            seen = set()
            count = 0
            for row in data["compile_comparisons"]:
                coord = tuple(str(row[f]) for f in DIMS)
                check(coord not in seen, "repeated cycle coordinate")
                seen.add(coord)
                if coord not in keys:
                    continue
                part = row["comparison"]
                a, b = part["statistics"]
                t = part["significance_threshold"]
                rel = part["is_relevant"]
                check(
                    int(a) == a > 0 and int(b) == b > 0 and service_flag(a, b, t, 2) == rel,
                    "cycle statistics",
                )
                kept.append(
                    dict(
                        event=e.pr,
                        variant=pr,
                        cell=keys[coord],
                        base=int(a),
                        value=int(b),
                        relevant=int(rel),
                        threshold=repr(t),
                    )
                )
                count += 1
            sources.append(
                dict(
                    **info,
                    status="ok",
                    n=len(seen),
                    kept=count,
                    fetched=meta["fetched"],
                    sha256=meta["sha256"],
                )
            )
    write(out / "sources.csv", sources)
    write(out / "cycles.csv", kept)
    (out / "SHA256SUMS").write_text(
        "".join(f"{digest((out / f).read_bytes())}  {f}\n" for f in ("cycles.csv", "sources.csv"))
    )
    print(len(sources), "sources,", len(kept), "values on instruction flags")


def reader_rows(e, archive):
    data = [r for r in rows(archive / "members.csv") if int(r["event"]) == e.pr]
    check([m.number for m in e.meta] == [int(d["member"]) for d in data], "counter roster")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    parser.add_argument("--output", type=Path, default=ROOT / "cycles")
    parser.add_argument("--export", action="store_true", help="offline release, no network")
    args = parser.parse_args()
    client = Cache(args.cache, offline=args.export, pause=3.0)
    if args.export:
        release(args.archive, client, args.output)
    else:
        jobs = list(panels(args.archive, args.results))
        print(len(jobs), "comparisons", flush=True)
        collect(client, jobs, metric=COUNTER)
