"""Separate relative speed, whole-job and step constraints after the package trial."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import serial_packages as experiment


def split(ns, base, caps):
    if len(base) != 2 or len(ns) != 2 or len(caps) != 2 or min(*base, *ns, *caps) <= 0:
        raise ValueError("Expected two positive stage times and limits")
    save = 5 * sum(ns) < 4 * sum(base)
    job = sum(ns) <= sum(caps)
    local = [a <= b for a, b in zip(ns, caps, strict=True)]
    return {
        "saving": save,
        "total": job,
        "job": save and job,
        "collection": local[0],
        "execution": local[1],
        "both": save and job and all(local),
    }


def describe(rows, plan, limits, k):
    if not 0 < k <= len(rows) or any(x is None for x in rows):
        raise ValueError("Incomplete support panel")
    choices = [plan.rule.lookup(mask) for mask in range(4)]
    data = {}
    for arm in sorted(plan.arms):
        ns = [x.elapsed[arm] for x in rows]
        checks = [split(a, x.elapsed[0], limits) for a, x in zip(ns, rows, strict=True)]
        data[str(arm)] = {
            "median_ns": [median(t) for t in zip(*ns, strict=True)],
            "total_ns": median(sum(a) for a in ns),
            "counts": {key: sum(v[key] for v in checks) for key in checks[0]},
            "masks": [
                sum(
                    c["job"]
                    and (not mask & 1 or c["collection"])
                    and (not mask & 2 or c["execution"])
                    for c in checks
                )
                for mask in range(4)
            ],
        }
    bound = []
    for m, action in enumerate(choices):
        bound.append(data[str(action)]["masks"][m])
        if action == 3:
            bound.extend(len(rows) - data[str(b)]["masks"][m] for b in (1, 2))
    return {
        "n": len(rows),
        "cutoff": k,
        "minimum": min(bound),
        "pass": min(bound) >= k,
        "arms": data,
    }


def clocks(root):
    stats = defaultdict(Counter)
    with gzip.open(root / "serial-packages" / experiment.ARCHIVE, "rt") as f:
        for block in map(json.loads, f):
            name, phase = block["spec"][:2]
            for item in block["items"]:
                b, a = item["before"], item["after"]
                if a and b:
                    stats[name, phase].update({k: a[k] - b[k] for k in a})
                    stats[name, phase]["coverage"] += 1
    return stats


def study(root):
    archive = root / "serial-packages"
    stats = json.loads((archive / "study.json").read_text())["packages"]
    other = clocks(root)
    records = {}
    for case in experiment.stream(archive, root):
        original = stats[case.name]
        if not original["choices"]:
            if case.rows:
                raise ValueError("Unexpected rows on unselected workload")
            continue
        report = original["plans"]["serial"]
        names = ("warm", "monitor", "pilot", "confirm", "assess")
        counters = {p: dict(other[case.name, p]) for p in names}
        if sum(map(Counter, counters.values()), Counter()) != original["runtime"]["clocks"]:
            raise ValueError("Missing clock block")
        confirmation = None
        if report["timely"]:
            confirmation = describe(case.rows, case.plan, case.target.limits, report["k"])
            if confirmation["pass"] != report["issued"]:
                raise ValueError("Changed confirmation")
        assessments = [describe(r, case.plan, case.target.limits, 11) for r in case.assessment]
        if [x["pass"] for x in assessments] != original["held"]:
            raise ValueError("Changed later evidence")
        records[case.name] = {
            "confirmation": confirmation,
            "assessment": assessments,
            "limits_ns": list(case.target.limits),
            "choices": original["choices"],
            "cgroup": counters,
        }
    if len(records) != sum(bool(r.get("choices")) for r in stats.values()):
        raise ValueError("Missing a proposal")
    return records


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, default=Path("results"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    records = study(args.results)
    path = args.results / "serial-packages" / "audit.json"
    if args.verify:
        if records != json.loads(path.read_text()):
            raise ValueError("Different upper and lower witnesses")
    else:
        with path.open("x") as f:
            json.dump(records, f, indent=2, sort_keys=True, allow_nan=False)
            f.write("\n")
    print(len(records), "nominations")
    for name, x in records.items():
        if x["confirmation"] and x["confirmation"]["pass"]:
            arm = str(x["choices"][-1])
            print(name, [r["arms"][arm]["counts"] for r in [x["confirmation"], *x["assessment"]]])
