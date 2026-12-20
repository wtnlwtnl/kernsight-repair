"""Rebuild the nine main figures and two tables with their numerical coordinates."""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHARTS = (
    "contracts",
    "onset",
    "lattice",
    "targets",
    "detectors",
    "context",
    "assignments",
    "fixture",
    "selection",
)
NROWS = {
    "f1_requests": 80,
    "f2a_alarm": 33,
    "f2b_pilot": 12,
    "f2c_confirmation": 8,
    "f3a_rule": 8,
    "f3b_tests": 10,
    "f4a_changes": 6,
    "f4b_radius": 9 * 2002,
    "f5_alarms": 18,
    "f6a_patterns": 5,
    "f6bc_schedules": 6,
    "f7_intervals": 10,
    "f8_fixtures": 180,
    "f9a_scores": 13,
    "f9b_levels": 715,
    "f9c_paths": 14,
    "t1_rules": 44,
    "t2_methods": 48,
}
SERIES = ("Discovery", "Repeat", "One call")


def parse_rows(tex, width):
    for line in tex.splitlines():
        if line == r"\midrule":
            continue
        cells = line.removesuffix(r" \\").split(" & ")
        if len(cells) != width or cells[-1].endswith("\\"):
            raise ValueError(f"Unexpected row in typeset table {line}")
        yield cells


def score(cell, n):
    if cell == "--":
        return {"supported": None, "issued": None}
    if not re.fullmatch(r"[0-9]+/[0-9]+", cell):
        raise ValueError(f"Expected supported/issued, read {cell}")
    supported, issued = map(int, cell.split("/"))
    if not 0 <= supported <= issued <= n:
        raise ValueError("Invalid frequency")
    return {"supported": supported, "issued": issued}


def tables(out, record):
    methods = ("Fixed", "Switch", "Rule", "Rule_5pp")
    for name, n, *values in parse_rows((out / "rule_rows.tex").read_text(), 6):
        for method, value in zip(methods, values, strict=True):
            record("t1_rules", series=name, trials=int(n), method=method, **score(value, int(n)))
    for name, *values in parse_rows((out / "policy_rows.tex").read_text(), 7):
        for i, value in enumerate(values):
            record(
                "t2_methods",
                method=name,
                target="all" if i < 3 else "job",
                series=SERIES[i % 3],
                trials=336,
                **score(value, 336),
            )


def check(book):
    if {k: len(v) for k, v in book.rows.items()} != NROWS or tuple(book.plots) != CHARTS:
        raise ValueError(
            f"Unexpected coverage {book.plots} {[(k, len(v)) for k, v in book.rows.items()]}"
        )
    curves = defaultdict(list)
    for r in book.rows["f4b_radius"]:
        curves[r["series"], r["policy"]].append(r["supported"])
    if any(len(y) != 2002 or y != sorted(y, reverse=True) for y in curves.values()):
        raise ValueError("Coverage must decrease or stay the same as the box grows")
    for row in book.rows["t1_rules"]:
        if row["series"] in SERIES and row["method"] in ("Rule", "Rule_5pp", "Fixed"):
            method = row["method"]
            y = curves[row["series"], "local" if method == "Fixed" else "rule"]
            if y[501 if method == "Rule_5pp" else 1] != row["supported"]:
                raise ValueError("Figure 4 and Table I disagree")
    for row in book.rows["f5_alarms"]:
        if (
            sum(row[k] for k in ("complete", "anchor_only", "other_timely", "silent", "early"))
            != 336
        ):
            raise ValueError("First-alarm partition does not cover every release")
    if sum(r["actions"] for r in book.rows["f6a_patterns"]) != 195:
        raise ValueError("Wrong number of actions")
    for row in book.rows["f8_fixtures"]:
        if row["hit"] and row["ratio"] > 1:
            raise ValueError("Action above its limit scored as a hit")

    branch = book.rows["f9b_levels"]
    if [r["radius_bp"] for r in branch if r["passes"] and not r["majority"]] != [282]:
        raise ValueError("Different counterexample")
    if sum(r["adaptive_attained"] for r in book.rows["f9c_paths"]) != 1093:
        raise ValueError("Unexpected adaptive error count")


def run(out):
    if not __debug__:
        raise ValueError("Use ordinary Python with assertions enabled")
    os.environ.update(SOURCE_DATE_EPOCH="1797638400", FORCE_SOURCE_DATE="1", TZ="UTC")
    sys.path[:0] = [str(HERE), str(HERE.parent)]
    import matplotlib
    import outcomes
    import policies
    import rollbacks
    import rows
    from source_rows import capture, record

    rollbacks.font()
    matplotlib.rcParams["svg.hashsalt"] = "deadline-graphics"
    out.mkdir(parents=True, exist_ok=False)
    with capture(out) as book:
        for draw in (
            rollbacks.motivating,
            rollbacks.onset,
            policies.lattice,
            outcomes.targets,
            outcomes.detectors,
            outcomes.context,
            outcomes.assignments,
            outcomes.fixture,
            outcomes.selection,
        ):
            draw(out)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            rows.rules(work)
            rows.baseline(work)
            for name in ("rule_rows.tex", "policy_rows.tex"):
                (out / name).write_bytes((work / name).read_bytes())
        tables(out, record)
        check(book)
    print(
        f"Rebuilt {len(CHARTS)} figures, 2 tables and {len(NROWS)} CSVs with {sum(NROWS.values()):,} rows in {out}."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="New output directory")
    run(parser.parse_args().out)
