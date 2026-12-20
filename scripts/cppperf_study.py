"""Bound the fraction of CppPerf suite draws that hide at least one late test."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

from kernsight.masking import Panel, masking

if __package__:
    from .cppperf_data import encode, read
else:
    from cppperf_data import encode, read


LIMITS = ((150, 150), (110, 110), (125, 125), (200, 200), (125, 150))
STRESS = {"clock": (5_000_000, None), "omitted": (0, 30), "both": (5_000_000, 30)}


def ratios(f):
    return [f.numerator, f.denominator]


def result(out):
    if out is None:
        return {"masked": "unavailable", "without_saving": "unavailable"}
    return {
        "suite": ratios(out.suite),
        "no_saving": list(
            map(ratios, (out.suite_without_saving.lower, out.suite_without_saving.upper))
        ),
        "witness": out.witness,
        "late": ratios(out.late),
        "tests": out.tests,
        "masked": out.masked.category,
        "without_saving": out.without_saving.category,
        "masked_interval": list(map(ratios, (out.masked.lower, out.masked.upper))),
        "without_saving_interval": list(
            map(ratios, (out.without_saving.lower, out.without_saving.upper))
        ),
    }


def analyze(item):
    suite = Panel(*(tuple(v[1:]) for v in item["suite"]))
    labels = {k: Panel(tuple(x), tuple(y)) for k, _, x, y in item["tests"]}
    if len(labels) != len(item["tests"]):
        raise ValueError("Duplicate label")
    d = {
        k: item[k]
        for k in (
            "repository",
            "old",
            "new",
            "files",
            "suite_flag",
            "test_count",
            "test_regressions",
        )
    }
    d["flags_in_rows"] = sum(v for _, v, _, _ in item["tests"])
    d["labels"] = len(labels)
    for name in ("backout", "forward"):
        if name == "forward":
            suite = suite.reverse()
            labels = {k: v.reverse() for k, v in labels.items()}
        primary = masking(suite, labels)
        block = {f"{j}_{l}": result(masking(suite, labels, job=j, local=l)) for j, l in LIMITS}
        for check, (clock, m) in STRESS.items():
            out = masking(suite, labels, clock=clock, complete_to=m)
            if out and (
                not primary
                or out.masked.lower > primary.masked.lower
                or out.without_saving.lower > primary.without_saving.lower
            ):
                raise ValueError("Sensitivity bound higher than original")
            block[check] = (
                None
                if out is None
                else {
                    "masked": ratios(out.masked.lower),
                    "without_saving": ratios(out.without_saving.lower),
                    "witness": out.witness,
                    "tests": out.tests,
                }
            )
        d[name] = block
    return d


def certain(row, side="backout", kind="masked", key="150_150"):
    r = row[side][key]
    if key in STRESS:
        return bool(r and Fraction(*r[kind]) > Fraction(1, 2))
    return r[kind] == "every"


def census(rows, side, kind):
    d = {}
    for job, local in LIMITS:
        k = f"{job}_{local}"
        classes = Counter(r[side][k][kind] for r in rows)
        group = [r for r in rows if certain(r, side, kind, k)]
        d[k] = {
            **{i: classes[i] for i in ("every", "some", "none", "unavailable")},
            "projects": len({r["repository"] for r in group}),
        }
    for k in STRESS:
        hits = [r for r in rows if certain(r, side, kind, k)]
        d[k] = {
            "every": len(hits),
            "projects": len({r["repository"] for r in hits}),
            "unavailable": sum(r[side][k] is None for r in rows),
        }
    group = [r for r in rows if certain(r, side, kind)]
    repos = Counter(r["repository"] for r in rows)
    by = Counter(r["repository"] for r in group)
    d["primary"] = {
        "suite_flag": sum(r["suite_flag"] for r in group),
        "test_flag": sum(r["test_count"] > 0 for r in group),
        "both_flags": sum(r["test_count"] > 0 and r["suite_flag"] for r in group),
        "touching_multiple": sum(r["files"] > 1 for r in group),
        "regression_flag": sum(r["test_regressions"] > 0 for r in group),
        "by_project": by,
        "largest": max(by.values(), default=0),
        "without_one": {k: [len(group) - by[k], len(rows) - repos[k]] for k in sorted(repos)},
    }
    return d


def total(items):
    if len(items) != 347 or len({r["new"] for r in items}) != len(items):
        raise ValueError("Expected the entire roster")
    for row in items:
        for side in ("backout", "forward"):
            if certain(row, side, "without_saving") and not certain(row, side):
                raise ValueError("Contradictory lower bounds")
    return {
        "commits": len(items),
        "projects": len({r["repository"] for r in items}),
        "tests": sum(r["labels"] for r in items),
        "no_test": sum(not r["labels"] for r in items),
        "multiple_files": sum(r["files"] > 1 for r in items),
        "suite_flag": sum(r["suite_flag"] for r in items),
        "test_flag": sum(r["test_count"] > 0 for r in items),
        "test_regression_flag": sum(r["test_regressions"] > 0 for r in items),
        "either_flag": sum(r["test_count"] > 0 or r["suite_flag"] for r in items),
        "rows_with_flag": sum(r["flags_in_rows"] > 0 for r in items),
        "disagree_rows": sum(r["flags_in_rows"] != r["test_count"] for r in items),
        "both_directions": sum(certain(r) and certain(r, "forward") for r in items),
        **{
            side: {kind: census(items, side, kind) for kind in ("masked", "without_saving")}
            for side in ("backout", "forward")
        },
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    data = read(args.out)
    rows = [analyze(item) for item in data]
    d = total(rows)
    stream = b"".join(map(encode, rows))
    summary = (json.dumps(d, sort_keys=True, allow_nan=False, indent=2) + "\n").encode()
    report = args.out / "bounds.jsonl.gz"
    study = args.out / "study.json"
    if args.verify:
        if gzip.decompress(report.read_bytes()) != stream or study.read_bytes() != summary:
            raise ValueError("Published counts changed")
    else:
        with (
            report.open("xb") as fp,
            gzip.GzipFile(filename="", fileobj=fp, mode="wb", mtime=0) as f,
        ):
            f.write(stream)
        with study.open("xb") as f:
            f.write(summary)
    print({k: v for k, v in d.items() if not isinstance(v, dict)})
    for side in ("backout", "forward"):
        for name, x in d[side].items():
            print(side, name, x["150_150"], "both", x["both"])


if __name__ == "__main__":
    main()
