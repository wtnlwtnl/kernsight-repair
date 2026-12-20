"""Calibrate a first alarm and count sampling paths in the ASE 2026 detection archive."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

from kernsight import flag_runs as runs

ARCHIVE = "8ba346fdd14fd96a9615b5ebf1ac0052a206e2262e46f2206d28f541cc3d7a48"
PROGRAMS = ("curl", "ffmpeg", "jq", "openssl", "sqlite", "zstd")
POSITIONS = (0, 6, 12, 18, 24)
POLICIES = {"joint", "consecutive", "minimax", "band16", "band19", "late"}


def collect(data: bytes):
    if hashlib.sha256(data).hexdigest() != ARCHIVE:
        raise ValueError("Unexpected predictions, see docs/flag-runs.md")
    groups = defaultdict(dict)
    logical = {"False": 0, "True": 1}
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        key = (row["program"], logical[row["is_regression"]], row["input"])
        iteration = int(row["iteration"])
        if iteration in groups[key]:
            raise ValueError("Duplicate prediction")
        groups[key][iteration] = logical[row["detected"]]
    if {p for p, _, _ in groups} != set(PROGRAMS):
        raise ValueError("Unexpected programs")
    result = {}
    for p in PROGRAMS:
        result[p] = {}
        for label, name in enumerate(("healthy", "injected")):
            inputs = [v for (prog, k, _), v in groups.items() if prog == p and k == label]
            pooled = [flag for group in inputs for flag in group.values()]
            result[p][name] = {
                "groups": len(inputs),
                "rows": len(pooled),
                "flags": sum(pooled),
                "first": sum(i[min(i)] for i in inputs),
                "last": sum(i[max(i)] for i in inputs),
            }
    return {"sha256": ARCHIVE, "programs": result}


def check_counts(raw):
    if raw["sha256"] != ARCHIVE or set(raw["programs"]) != set(PROGRAMS):
        raise ValueError("Unexpected source")
    programs = raw["programs"]
    totals = {}
    for name, expected in [("healthy", 847), ("injected", 2525)]:
        items = [programs[p][name] for p in PROGRAMS]
        for x in items:
            if (
                any(type(v) is not int or v < 0 for v in x.values())
                or not x["rows"] >= x["groups"] >= 48
                or x["rows"] < x["flags"]
                or not all(
                    max(0, x["flags"] + x["groups"] - x["rows"])
                    <= x[which]
                    <= min(x["flags"], x["groups"])
                    for which in ("first", "last")
                )
            ):
                raise ValueError("Inconsistent group counts")
        totals[name] = {key: sum(x[key] for x in items) for key in items[0]}
        if totals[name]["groups"] != expected:
            raise ValueError("Unexpected group count")
    tp = totals["injected"]["flags"]
    fp = totals["healthy"]["flags"]
    f1 = Fraction(2 * tp, tp + fp + totals["injected"]["rows"])
    if round(f1, 3) != Fraction(867, 1000):
        raise ValueError("Could not reconcile F1")
    return {"totals": totals, "f1": str(f1)}


def policies():
    joint = runs.schedule()
    mini, optima, loss = runs.minimax(24, joint)
    options = {
        "first": (runs.Policy((1,) * 25, 24, False), joint),
        "two": (runs.Policy((2,) * 25, 24, False), joint),
        "paired_shape": (runs.Policy((8,) * 25, 24), joint),
        "minimax": (mini, joint),
        "consecutive": (runs.calibrate(24, joint, False), joint),
    }
    for mode in ("joint", "band16", "band19", "late", "alarm"):
        prices = runs.schedule(mode)
        options[mode] = runs.calibrate(24, prices), prices
    summary = {"individual": list(optima), "loss": loss, "policies": {}}
    paths = {}
    for name, (plan, prices) in options.items():
        bounds = runs.envelope(plan, prices)
        key = max(bounds, key=bounds.get)
        if name in POLICIES | {"alarm"} and bounds[key] > Fraction(1, 20):
            raise ArithmeticError("Infeasible design")
        fallback = max(runs.envelope(plan, joint).values())
        summaries = {
            "delays": list(plan.delays),
            "interrupted": plan.interrupted,
            "prices": list(map(str, prices)),
            "worst": str(bounds[key]),
            "at": list(key),
            "original_charge": str(fallback),
        }
        if prices == joint and name in POLICIES:
            summaries["loss"] = max(d - lo for d, lo in zip(plan.delays, optima))
        summary["policies"][name] = summaries
        paths[name] = {f"{h}/{k}": str(v) for (h, k), v in bounds.items()}
    return options, summary, paths


def score(stops, h):
    total = sum(stops)
    early = Fraction(sum(stops[1 : h + 1]), total)
    silent = Fraction(stops[0], total)
    return {
        "early": early,
        "silent": silent,
        "timely": 1 - early - silent,
        "eight": Fraction(sum(stops[h + 1 : h + 9]), total),
        "monitored": Fraction(sum((t or 24) * x for t, x in enumerate(stops)), total),
    }


def evaluate(raw):
    source = check_counts(raw)
    options, plans, bounds = policies()
    summary = {"source": source, "design": plans, "means": {}}
    orders = {}
    for iteration in ("first", "last"):
        means = {}
        for name, (plan, _) in options.items():
            means[name] = {}
            for h in POSITIONS:
                group = []
                for p in PROGRAMS:
                    rosters = [raw["programs"][p][cl] for cl in ("healthy", "injected")]
                    rows = [(r["groups"], r[iteration]) for r in rosters]
                    stops = runs.stop_counts(plan, *rows, h)
                    orders[f"{iteration}/{name}/{h}/{p}"] = list(stops)
                    group.append(score(stops, h))
                means[name][str(h)] = {
                    k: round(float(sum(r[k] for r in group) / len(group)), 8) for k in group[0]
                }
            m = means[name]["12"]
            print(
                iteration,
                name,
                *(m[key] for key in ("early", "timely", "eight", "silent", "monitored")),
                flush=True,
            )
        summary["means"][iteration] = means
    return summary, {"envelopes": bounds, "counts": orders}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/flag-runs"))
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    source = args.out / "input.json"
    analysis = args.out / "study.json"
    stats = args.out / "paths.json.gz"
    if args.csv:
        raw = collect(args.csv.read_bytes())
    else:
        raw = json.loads(source.read_text())
    summary, counts = evaluate(raw)
    if args.verify:
        if (
            raw != json.loads(source.read_text())
            or summary != json.loads(analysis.read_text())
            or counts != json.loads(gzip.decompress(stats.read_bytes()))
        ):
            raise ValueError("Changed archive, calendars or first-stop counts")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        for path, item in [(source, raw), (analysis, summary)]:
            path.write_text(json.dumps(item, sort_keys=True, indent=2) + "\n")
        stats.write_bytes(
            gzip.compress(
                json.dumps(counts, sort_keys=True, separators=(",", ":")).encode(), mtime=0
            )
        )


if __name__ == "__main__":
    main()
