"""Matched preparation policies for the two-site Polars suites with common assessment."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median

import suite_order_trial as trial
import suite_study as base
from grouping_study import paired_test

MODES = trial.ORDERS


def examine(spec, t, chart, transcript):
    rows, guards, invalid, wall = transcript
    limits = tuple(map(float, 1.5 * chart.expected[0]))
    order = base.rank(chart, t)
    target = base.minimal.Target(limits, order)
    held = rows["held"]
    audit = base.ref.full(held, limits, base.FAMILY, guards)
    ok = audit.eligible(33)
    doc = {
        **spec,
        "alarm": t,
        "invalid": invalid,
        "wall": wall,
        "first": trial.periods(spec)[0],
        "possible": bool(ok.any(0).all()),
        "constant_possible": bool(ok.all(1).any()),
        "possible_anchor": bool(ok[:, -1].any()),
        "possible_pair": bool(ok[3, -1]),
    }
    for mode in MODES:
        batch = rows[mode]
        if (
            len(batch) != 19
            or len(held) != 64
            or {r.token for r in batch} & {r.token for r in held}
        ):
            raise ValueError("Incorrect split")
        record = base.review(order, limits, batch, held, guards, audit)
        mask = record["mask"]
        if mask:
            counts = [[0, 0], [0, 0]]
            for r in batch[3:]:
                which = int(r.order.index(mask) < r.order.index(0))
                counts[which][0] += int(
                    r.valid[mask] and target.timely(r.elapsed[0], r.elapsed[mask])
                )
                counts[which][1] += 1
            record["current_first"], record["action_first"] = counts
        doc[mode] = record
    return doc


def supported(record, anchor):
    if not record["mask"]:
        return False
    return record["anchor_supported"] if anchor else record["maps"]["boundary"]["supported"]


def contrast(records, n, anchor=False):
    if n < len(records):
        raise ValueError("Census is smaller than its active subset")
    c = Counter(tuple(supported(r[name], anchor) for name in MODES) for r in records)
    return {
        "both": c[True, True],
        "neither": n - len(records) + c[False, False],
        **paired_test(c[False, True], c[True, False]),
    }


def summarize(rows, n):
    result = {
        "n": n,
        "timely": len(rows),
        "same_proposal": sum(r["shared"]["mask"] == r["separate"]["mask"] != 0 for r in rows),
        "complete": contrast(rows, n),
        "anchor": contrast(rows, n, True),
        "seconds": {
            period: sum(r["wall"][period] for r in rows) / 1e9
            for period in (*MODES, "held", "check")
        },
        **{
            k: sum(r[k] for r in rows)
            for k in (
                "possible",
                "constant_possible",
                "possible_anchor",
                "possible_pair",
                "invalid",
            )
        },
    }
    for mode in MODES:
        group = [r[mode] for r in rows]
        stats = base.verdicts(group)
        stats["first"] = sum(r["first"] == mode for r in rows)
        stats["median_ms"] = median(r["wall"][mode] for r in rows) / 1e6 if rows else None
        for size, masks in (("one", (1, 2)), ("two", (3,))):
            picked = [p for p in group if p["mask"] in masks]
            stats[size] = {
                k: [sum(p[k][i] for p in picked) for i in range(2)]
                for k in ("current_first", "action_first")
            }
        result[mode] = stats
    return result


def evaluate(out, suite, verify):
    rows = [examine(*args) for args in trial.stream(out, suite)]
    census = trial.base.cases()
    summary = {}
    for sham, name in ((False, "change"), (True, "sham")):
        active = [r for r in rows if r["sham"] == sham]
        population = [r for r in census if r["sham"] == sham]
        summary[name] = summarize(active, len(population))
        for cell in trial.base.CHANGES:
            selected = [r for r in active if r["cell"] == cell]
            summary[f"{name}_{cell}"] = summarize(
                selected, sum(p["cell"] == cell for p in population)
            )
    archive = out / "decisions.json.gz"
    report = out / "study.json"
    if verify:
        with gzip.open(archive, "rt") as f:
            if json.load(f) != rows or json.loads(report.read_text()) != summary:
                raise ValueError("Paired decision results changed")
    else:
        if archive.exists() or report.exists():
            raise FileExistsError("Do not replace archived analyses")
        archive.write_bytes(gzip.compress(json.dumps(rows, allow_nan=False).encode(), mtime=0))
        report.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    print(json.dumps({k: summary[k] for k in ("change", "sham")}, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--suite", type=Path, default=Path("results/suite"))
    cli.add_argument("--out", type=Path, default=Path("runs/suite-order"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    evaluate(args.out, args.suite, args.verify)
