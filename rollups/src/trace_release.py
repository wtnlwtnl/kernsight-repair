"""Export measured master-series points. Empty entries were interpolated by the service."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import struct
from pathlib import Path

from net import digest
from records import ARCHIVE, ROOT, X86, check, rows
from score import write
from trace_fetch import fetch

PROFILES = dict(check="Check", debug="Debug", opt="Opt", doc="Doc", **{"doc-json": "DocJson"})


def binary32(value):
    return struct.unpack("f", struct.pack("f", value))[0]


def release(cache, archive, dest):
    dest.mkdir(parents=True, exist_ok=True)
    traces = {}
    sources = {}
    commits = None
    for threads in ["1", "4"]:
        data, src = fetch(cache, threads, True)
        if commits is not None:
            check(commits == data["commits"], "timelines disagree")
        commits = data["commits"]
        traces[threads] = data["benchmarks"]
        sources[threads] = src
    check(len(commits) == len({sha for _, sha in commits}), "duplicate commit")
    write(
        dest / "timeline.csv",
        [dict(position=i, timestamp=t, sha=sha) for i, (t, sha) in enumerate(commits)],
    )
    covered = 0
    available = 0
    with (
        (dest / "trace.csv.gz").open("wb") as f,
        gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0, compresslevel=6) as g,
        io.TextIOWrapper(g, encoding="ascii", newline="") as text,
    ):
        writer = csv.writer(text, lineterminator="\n")
        writer.writerow(["cell", *range(len(commits))])
        for m in rows(archive / "cells.csv"):
            if m["target"] != X86 or m["backend"] != "llvm":
                continue
            available += 1
            data = (
                traces[m["frontend_threads"]]
                .get(m["benchmark"], {})
                .get(PROFILES[m["profile"]], {})
                .get(m["scenario"])
            )
            if not data:
                continue
            interpolated = set(data["interpolated_indices"])
            check(len(data["points"]) == len(commits), "bad timeline length")
            values = []
            for i, y in enumerate(data["points"]):
                if i in interpolated:
                    values.append(None)
                    continue
                value = binary32(y)
                check(value > 0 and int(value) == value, "noninteger point")
                values.append(int(value))
            writer.writerow([m["cell"], *values])
            covered += 1
    (dest / "provenance.json").write_text(json.dumps(sources, indent=2, sort_keys=True) + "\n")
    (dest / "SHA256SUMS").write_text(
        "".join(
            f"{digest((dest / file).read_bytes())}  {file}\n"
            for file in ("timeline.csv", "trace.csv.gz", "provenance.json")
        )
    )
    print(len(commits), "master positions", covered, "series for", available, "keys")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("--archive", type=Path, default=ARCHIVE)
    p.add_argument("--output", type=Path, default=ROOT / "history")
    arg = p.parse_args()
    release(arg.cache, arg.archive, arg.output)
