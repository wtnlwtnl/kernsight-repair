"""Generate the manuscript example and a self-contained interactive audit."""

from __future__ import annotations

import argparse
import gzip
import json
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT = ROOT / "results/workloads/workloads.json.gz"
EXAMPLES = (
    ([3, 40, 9, 141, 10, 53, 142, 154], [0, 0, 9, 4, 0, 3, 2, 12], 2),
    ([55, 164, 57, 156, 147, 159, 46, 146], [0, 1, 6, 0, 0, 0, 10, 0], 6),
    ([8, 7, 151, 50, 152, 51, 58, 153], [0, 3, 11, 13, 11, 9, 10, 2], 7),
)
LABELS = ("∅", "A", "B", "AB", "C", "AC", "BC", "ABC")


def hit_matrix(values, gain=20, cap=True):
    return [
        [
            100 * v < (100 - gain) * base and (not cap or 2 * v <= 3 * ref)
            for v, base, ref in zip(vector, values[0], values[7], strict=True)
        ]
        for vector in values
    ]


def cases(source=DEFAULT):
    with gzip.open(source, "rt") as f:
        data = json.load(f)
        t = data["systems"]["lrzip"]
    rows = {int(ids[0]): (v, c) for v, ids, c in t["vectors"] if len(ids) == 1}
    result = []
    for identifiers, counts, pick in EXAMPLES:
        options, cost = zip(*(rows[i] for i in identifiers), strict=True)
        values = [[Fraction(z) * 100 for z in vector] for vector in cost]
        if any(y.denominator != 1 for r in values for y in r):
            raise ValueError("Unexpected unit precision")
        columns = []
        for j in (1, 2, 4):
            indices = [
                i for i, (a, b) in enumerate(zip(options[0], options[j], strict=True)) if a != b
            ]
            if len(indices) != 1:
                raise ValueError("Unrecognized switch")
            columns.append(indices[0])
        if len(set(columns)) != 3:
            raise ValueError("Repeated switch")
        for j, row in enumerate(options):
            combo = options[0].copy()
            for i, col in enumerate(columns):
                if j & (1 << i):
                    combo[col] = options[7][col]
            if row != combo:
                raise ValueError("Misaligned comparison")
        times = [list(map(int, vector)) for vector in values]
        hits = hit_matrix(times)
        if [sum(v) for v in hits] != counts or len(t["workloads"]) != 13:
            raise ValueError("Unexpected example")
        names = [t["options"][j] for j in columns]
        if not set(names) <= {
            "nice",
            "multithreading",
            "unlimitedWindowSize",
            "disableLzoCompressibilityTesting",
        }:
            raise ValueError("Unknown option")
        code = next(
            k
            for k, v in zip(t["options"], options[0], strict=True)
            if v == "1" and k in {"bzip2", "lzo", "zpaq"}
        )
        result.append(
            {
                "ids": identifiers,
                "times": times,
                "options": names,
                "initial": [int(options[0][j]) for j in columns],
                "select": pick,
                "codec": code,
                "work": t["workloads"],
            }
        )
    return result


def render(source=DEFAULT):
    text = (HERE / "explorer.template.html").read_text()
    if text.count("__SAMPLES__") != 1:
        raise ValueError("Missing sample slot")
    data = json.dumps(cases(source), ensure_ascii=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    return text.replace("__SAMPLES__", data)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=HERE / "explorer.html")
    p.add_argument("--source", type=Path, default=DEFAULT)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    content = render(args.source)
    if args.verify:
        if args.out.read_text() != content:
            raise ValueError("Explorer out of date")
    else:
        args.out.write_text(content)
    print("Three cubes, 24 vertices, 312 timing cells checked against the archive.")


if __name__ == "__main__":
    main()
