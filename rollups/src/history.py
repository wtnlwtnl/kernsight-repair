"""Offline alignment and exact one-step fits on centered master histories."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import struct
from fractions import Fraction
from pathlib import Path
from statistics import median

from records import ARCHIVE, ROOT, X86, Reader, check, rows
from score import detail, write

WINDOWS = {5: 3, 4: 2, 7: 3}


def rounded(value):
    return int(struct.unpack("f", struct.pack("f", value))[0])


def read_history(path):
    for line in (path / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ")
        check(
            Path(name).name == name
            and hashlib.sha256((path / name).read_bytes()).hexdigest() == digest,
            "history integrity check",
        )
    commits = list(rows(path / "timeline.csv"))
    where = {r["sha"]: i for i, r in enumerate(commits)}
    check(
        len(where) == len(commits) and all(int(r["position"]) == i for i, r in enumerate(commits)),
        "timeline order",
    )
    traces = {}
    with gzip.open(path / "trace.csv.gz", "rt", encoding="ascii", newline="") as f:
        source = csv.reader(f)
        check(next(source) == ["cell", *map(str, range(len(where)))], "trace schema")
        for row in source:
            k = int(row[0])
            check(k not in traces and len(row) == 1 + len(where), "duplicate or incomplete trace")
            traces[k] = tuple(int(v) if v else None for v in row[1:])
    return where, traces


def segment(values, loss):
    if loss == "l1":
        level = median(values)
        return sum(abs(x - level) for x in values), level
    if loss != "l2":
        raise ValueError("fit uses l1 or l2")
    total = sum(values)
    return sum(x * x for x in values) - Fraction(total * total, len(values)), Fraction(
        total, len(values)
    )


def fit(x, margin, loss):
    """Return unique minimizing split and direction, with explicit ties."""
    check(margin >= 1 and len(x) >= 2 * margin and all(v is not None for v in x), "unsupported fit")
    best = None
    winners = []
    for cut in range(margin, len(x) - margin + 1):
        left, a = segment(x[:cut], loss)
        right, b = segment(x[cut:], loss)
        err = left + right
        if best is None or err < best:
            best = err
            winners = []
        if err == best:
            winners.append((cut, (b > a) - (a > b)))
    return winners[0] if len(winners) == 1 else (None, 0)


def inspect(obs, trace, pos, radius):
    if trace is None:
        return "absent"
    if pos < radius or pos + radius > len(trace):
        return "edge"
    if None in trace[pos - radius : pos + radius]:
        return "interpolated"
    if trace[pos - 1 : pos + 1] != (rounded(obs.a), rounded(obs.b)):
        return "different_value"
    return "ok"


def trace_score(reader, history):
    where, traces = read_history(history)
    diagnostic = []
    panel = []
    for e in reader.cohort():
        pos = where[e.row["version"]]
        check(where[e.row["base"]] == pos - 1, "parent alignment")
        flags = e.flags()
        if not flags:
            continue
        complete = len(e.common(flags)) == len(flags)
        names = {e.cells[k]["benchmark"] for k in flags}
        controls = [
            k
            for k, v in e.whole.items()
            if complete
            and e.cells[k]["target"] == X86
            and not v.relevant
            and e.cells[k]["benchmark"] in names
        ]
        for w, margin in WINDOWS.items():
            subsets = {t: [] for t in ("supported", "median", "l1", "l2", "both")}
            for group, keys in (("flag", flags), ("control", controls)):
                for k in keys:
                    obs = e.whole[k]
                    trace = traces.get(k)
                    valid = inspect(obs, trace, pos, w)
                    result = dict(
                        event=e.pr,
                        cell=k,
                        complete=int(complete),
                        kind=group,
                        w=w,
                        position=pos,
                        status=valid,
                        median_bp=None,
                        l1=None,
                        l1_sign=None,
                        l2=None,
                        l2_sign=None,
                    )
                    if valid == "ok":
                        y = trace[pos - w : pos + w]
                        old, new = median(y[:w]), median(y[w:])
                        result["median_bp"] = 10000 * (new - old) / old
                        for method in ("l1", "l2"):
                            result[method], result[method + "_sign"] = fit(y, margin, method)
                        if group == "flag" and complete:
                            subsets["supported"].append(k)
                            if new > old:
                                subsets["median"].append(k)
                            agrees = []
                            for method in ("l1", "l2"):
                                flag = result[method] == w and result[method + "_sign"] > 0
                                if flag:
                                    subsets[method].append(k)
                                agrees.append(flag)
                            if all(agrees):
                                subsets["both"].append(k)
                    diagnostic.append(result)
            if complete:
                for key, subset in subsets.items():
                    if subset:
                        metrics = detail(e, subset, key)
                    else:
                        metrics = dict(
                            event=e.pr,
                            domain=key,
                            d=0,
                            any_members=0,
                            best=0,
                            union=0,
                            gain=0,
                            unmatched=0,
                        )
                    panel.append(dict(**metrics, w=w, full=len(flags)))
    return diagnostic, panel


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ARCHIVE)
    parser.add_argument("--history", type=Path, default=ROOT / "history")
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    opt = parser.parse_args()
    diagnostics, panels = trace_score(Reader(opt.input), opt.history)
    write(opt.output / "trace_fits.csv", diagnostics)
    write(opt.output / "trace_panels.csv", panels)
    print(len(diagnostics), "fits", len(panels), "panel rows")
