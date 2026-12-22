"""Compare the same compiler files under two glibc per-thread cache settings."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

from records import check
from reexport_cases import BASE, HERE
from reexport_objects import difference, tables
from score import write


def abs_range(triple):
    _, lo, hi = triple
    return (0 if lo <= 0 <= hi else min(abs(lo), abs(hi))), max(abs(lo), abs(hi))


def sensitivity(a, b):
    """Change on disabling the cache (a is count zero, b is seven)."""
    amin, amax = abs_range(a)
    bmin, bmax = abs_range(b)
    d, low, high = difference(a, b)
    return dict(
        off=a[0],
        seven=b[0],
        change=d,
        low=low,
        high=high,
        half=int(abs(b[0]) > 0 and 2 * abs(a[0]) <= abs(b[0])),
        half_every=int(bmin > 0 and 2 * amax <= bmin),
        off_abs_low=amin,
        off_abs_high=amax,
        seven_abs_low=bmin,
        seven_abs_high=bmax,
    )


def compare(folder, original, edits):
    panels = {}
    identities = set()
    for n in (0, 7):
        sub = folder / str(n)
        panels[n] = tables(sub, original, edits, n)
        for file in sub.glob("*.json.gz"):
            item = json.loads(gzip.decompress(file.read_bytes()))["allocator"]
            identities.add((item["loader"], item["libc"], item["version"]))
    check(len(identities) == 1, "different runtimes")
    combined = {}
    for group in ("trace_files", "trace_states"):
        combined[group.replace("trace", "cache")] = [
            dict(setting=n, **r) for n, t in panels.items() for r in t[group]
        ]
    differences = []
    for a, b in zip(panels[0]["trace_states"], panels[7]["trace_states"], strict=True):
        info = {key: a[key] for key in ("version", "image", "subset")}
        check(all(b[key] == v for key, v in info.items()), "wrong pairing")

        def values(r):
            return (r["change"], r["low"], r["high"])

        differences.append(dict(**info, **sensitivity(values(a), values(b))))
    combined["cache_sensitivity"] = differences
    return combined


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=HERE / "allocator")
    p.add_argument("--original", type=Path, default=BASE)
    p.add_argument("--edits", type=Path, default=HERE)
    p.add_argument("--output", type=Path, default=HERE / "results")
    a = p.parse_args()
    for name, rows in compare(a.folder, a.original, a.edits).items():
        write(a.output / (name + ".csv"), rows)
        if name == "cache_sensitivity":
            for r in rows:
                if r["subset"] == "all" and r["image"] in ("all", "libc"):
                    print(r)
