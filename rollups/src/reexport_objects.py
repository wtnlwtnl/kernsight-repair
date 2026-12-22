"""Partition instruction counts by loaded object on the three failed incremental checks."""

from __future__ import annotations

import argparse
import gzip
import json
import re
from collections import Counter
from pathlib import Path

from records import check
from reexport_cases import BASE, HERE, PRIMARY
from reexport_trace import CELLS, W, by_total, read_row
from score import write
from transfer_results import hex64

FILES = ("driver", "rustc", "llvm", "loader", "libc", "other", "unmapped")
VERSIONS = (W, PRIMARY, "1011")
CLASS = ("named", "unresolved")
ALLOWED = {f"{image}.{kind}" for image in FILES for kind in CLASS}
FLAGS = (
    "--tool=callgrind",
    "--compress-strings=no",
    "--compress-pos=no",
    "--dump-instr=yes",
    "--dump-line=no",
)


def image(path):
    name = Path(path).name
    if name.startswith("librustc_driver-") and name.endswith(".so"):
        return "driver"
    if name == "rustc":
        return "rustc"
    if name.startswith("libLLVM"):
        return "llvm"
    if name.startswith("ld-linux") or name.startswith("ld-"):
        return "loader"
    if name.startswith(("libc.", "libc-")):
        return "libc"
    return "unmapped" if name.startswith("???") else "other"


def parse(source):
    """An ob belongs to fn. A cob belongs to the callee and affects only inclusive costs."""
    summary = totals = obj = kind = None
    skip = False
    headers = []
    counts = Counter()
    for line in source:
        line = line.rstrip()
        if skip:
            check(line.startswith("0x"), "inclusive cost expected")
            skip = False
        elif line.startswith("calls="):
            skip = True
        elif line.startswith("ob="):
            obj = image(line[3:])
            kind = None
        elif line.startswith("fn="):
            value = line[3:]
            kind = (
                "unresolved"
                if not value or value.startswith("???") or re.match(r"^0x[0-9a-fA-F]+($|:)", value)
                else "named"
            )
        elif line.startswith(("events:", "positions:")):
            headers.append(line)
        elif line.startswith("summary:"):
            check(summary is None, "duplicate summary")
            summary = int(line.split()[1])
        elif line.startswith("totals:"):
            check(totals is None, "duplicate total")
            totals = int(line.split()[1])
        elif line.startswith("0x"):
            _, hits = line.split()
            check(obj in FILES and kind in CLASS and int(hits) >= 0, "no current object or function")
            counts[obj + "." + kind] += int(hits)
    check(not skip and sorted(headers) == ["events: Ir", "positions: instr"], "Callgrind format")
    check(summary == totals == counts.total() > 0, "inclusive cost or incomplete profile")
    return counts


def validate(folder, version, k, original, edits, setting=None):
    data = json.loads(gzip.decompress((folder / f"{version}-{k}.json.gz").read_bytes()))
    check(all(r["flags"] == list(FLAGS) for r in data["runs"]), "profile flags")
    check(
        data["counts"].keys() <= ALLOWED and any(n.startswith("driver.") for n in data["counts"]),
        "loaded objects",
    )
    if setting is not None:
        record = data["allocator"]
        check(
            setting in (0, 7)
            and record["tunable"] == f"glibc.malloc.tcache_count={setting}"
            and record["observed"] == setting,
            "allocator setting",
        )
        check(
            record["version"].startswith("glibc ")
            and hex64(record["libc"])
            and hex64(record["loader"]),
            "runtime identity",
        )
    else:
        check("allocator" not in data, "unexpected allocator override")
    return read_row(folder, version, k, original, edits, by_object=True)[0]


def per_object(vectors, img, subset):
    def count(row):
        return sum(
            v
            for key, v in row.items()
            if (img == "all" or key.startswith(img + "."))
            and (subset == "all" or key.endswith("." + subset))
        )

    values = [count(row) for row in vectors]
    return values[by_total(vectors)], min(values), max(values)


def difference(a, b):
    return a[0] - b[0], a[1] - b[2], a[2] - b[1]


def tables(folder, original, edits, setting=None):
    versions = VERSIONS if setting is None else VERSIONS[:2]
    check(
        {p.name for p in folder.glob("*.json.gz")}
        == {f"{v}-{k}.json.gz" for v in versions for k in CELLS},
        "profile coverage",
    )
    rows = {(v, k): validate(folder, v, k, original, edits, setting) for v in versions for k in CELLS}
    individual = []
    crossed = []
    for version in versions[1:]:
        for img in ("all", *FILES):
            for subset in ("all", "unresolved"):
                changes = {}
                for k in CELLS:
                    a = per_object(rows[version, k], img, subset)
                    b = per_object(rows[W, k], img, subset)
                    d, lo, hi = changes[k] = difference(a, b)
                    individual.append(
                        dict(
                            cell=k,
                            version=version,
                            image=img,
                            subset=subset,
                            candidate=a[0],
                            baseline=b[0],
                            change=d,
                            low=lo,
                            high=hi,
                        )
                    )
                d, lo, hi = difference(changes[184], changes[185])
                crossed.append(
                    dict(version=version, image=img, subset=subset, change=d, low=lo, high=hi)
                )
    return dict(trace_files=individual, trace_states=crossed)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=HERE / "objects")
    p.add_argument("--original", type=Path, default=BASE)
    p.add_argument("--edits", type=Path, default=HERE)
    p.add_argument("--output", type=Path, default=HERE / "results")
    a = p.parse_args()
    data = tables(a.folder, a.original, a.edits)
    for name, rows in data.items():
        write(a.output / (name + ".csv"), rows)
    for r in data["trace_states"]:
        if r["subset"] == "all":
            print(r["version"], r["image"], r["change"], r["low"], r["high"])
