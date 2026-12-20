"""Reconstruct two-stage alarms and decisions on upstream CPython repairs."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import dbregress_study as study
import language_data as data
import language_trial as trial

STAGES = ("gzip", "raw")
SIGNATURES = ("untyped", "typed")


def normalize(row):
    """Preserve validity in both stages. A missing value cannot supply either type of vote."""
    ok = row["valid"]
    out = {"valid": ok}
    for i, k in enumerate(study.data.STAGES):
        if not ok:
            out[k] = {"status": "bad" if row["status"] == "ok" else row["status"]}
        else:
            r = row["observed"]["stages"][i]
            out[k] = {"status": "ok", "time": r["ns"], "rows": r["count"], "digest": r["digest"]}
    return out


def jobs(info, measurements):
    mode = info["mode"]
    physical = trial.targets(mode)
    count = 1 if mode == trial.ARITHMETIC else 3
    phases = {}
    for f, groups in measurements.items():
        phases[f] = {}
        for i, records in groups.items():
            if f == "reference":
                keys = ["base"]
            elif f == "monitor":
                keys = ["base", "candidate"]
            elif f in ("preflight", "assess"):
                keys = list(physical)
            else:
                keys = ["candidate", *map(str, range(1, 1 << count))]
            if {physical[k] for k in keys} != set(records):
                raise ValueError("Binding set changed")
            phases[f][i] = {name: normalize(records[physical[name]]) for name in keys}
    return count, physical, phases


def names(alarm, kind):
    if alarm is None:
        return
    first, second = SIGNATURES if kind == trial.ARITHMETIC else STAGES
    lookup = {"job": "job", "primary": first, "control": second}
    alarm["trigger"] = [lookup[k] for k in alarm["trigger"]]


def fix_comparison(ref, assessment):
    pairs = []
    for t in assessment.values():
        parent = study.duration(ref, t["later"])
        restored = study.duration(ref, t["restored"])
        if parent is not None and restored is not None:
            pairs.append((study.aggregate(parent), study.aggregate(restored)))
    if not pairs:
        return {"n": 0}
    return {
        "n": len(pairs),
        "median_fixed_vs_parent": [median(b[i] / a[i] for a, b in pairs) for i in range(3)],
        "over_20": [sum(5 * b[i] < 4 * a[i] for a, b in pairs) for i in range(3)],
    }


def case(key, info, records):
    count, physical, phases = jobs(info, records)
    spec = {"name": key, "units": list(range(count))}
    build = {"groups": [[i] for i in range(count)], "versions": physical}
    out = study.one(spec, build, phases)
    names(out.get("alarm"), info["mode"])
    names(out.get("unchanged"), info["mode"])
    # Only count physical executions, including the reference/full-action alias on tarfile once.
    rows = [v for segment in records.values() for block in segment.values() for v in block.values()]
    out["calls"] = dict(Counter(r["status"] for r in rows))
    out["invalid_outputs"] = sum(r["status"] == "ok" and not r["valid"] for r in rows)
    out["elapsed"] = sum(r.get("elapsed", 0.0) for r in rows)
    out["peak_kib"] = max(
        (r["observed"]["rss_kib"] for r in rows if r["status"] == "ok"), default=None
    )
    out["mode"] = info["mode"]
    out["stages"] = list(SIGNATURES if info["mode"] == trial.ARITHMETIC else STAGES)
    if info["mode"] == trial.ARITHMETIC:
        out["upstream"] = fix_comparison(phases["preflight"][0]["candidate"], phases["assess"])
    else:
        out["project"] = info["project"]
        out["year"] = info["year"]
    return out


def tally(cases):
    bucket = defaultdict(list)
    for r in cases:
        bucket[r["mode"]].append(r)
    sections = {}
    for g, rows in bucket.items():
        result = study.tally(rows)
        result["invalid_outputs"] = sum(t["invalid_outputs"] for t in rows)
        result["anchors"] = dict(Counter(str(t["nominee"]) for t in rows if t["supported"]))
        full = "1" if g == trial.ARITHMETIC else "7"
        roles = ["base", "1", "later", "restored"] if full == "1" else list(map(str, range(1, 8)))
        successes = {}
        for k in roles:
            scores = [r["assessment"][k] for r in rows if "assessment" in r]
            successes[k] = [sum(x.get("hits", [0] * 4)[m] >= 11 for x in scores) for m in range(4)]
        result["held_hits"] = successes
        result["elapsed"] = sum(t["elapsed"] for t in rows)
        result["peak_kib"] = max(
            (t["peak_kib"] for t in rows if t["peak_kib"] is not None), default=None
        )
        sections[g] = result
    return sections


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/language"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    rows = [case(*record) for record in trial.read(args.out)]
    summary = tally(rows)
    doc = {"totals": summary, "cases": rows}
    output = args.out / "study.json"
    if args.verify:
        if doc != json.loads(output.read_text()):
            raise ValueError("Changed decisions")
    else:
        data.save(output, doc)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
