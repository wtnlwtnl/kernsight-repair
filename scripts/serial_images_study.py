"""Verify individual mask decisions, with and without pixel-normalized limits."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from functools import cache
from pathlib import Path
from statistics import median

import serial_images as trial

from kernsight import deadlines, minimal, order_rule, pilot, serial
from kernsight import policy_controls as pc

ASSESS = ("bsds", "large", "absolute")
AUDIT = "decisions.jsonl.gz"


@cache
def areas():
    return {j: w * h for j, w, h, _ in trial.images()["images"]}


def votes(rows, twice, arms, *, scale=False):
    """Count hits and misses directly, in integers. No rounding of times or pixel rates."""
    result = {}
    for a in arms:
        if not a:
            continue
        entries = [0] * 8
        correct = relative = total = 0
        for row in rows:
            if not row.valid[a]:
                continue
            correct += 1
            x = row.elapsed[a]
            if 5 * sum(x) >= 4 * sum(row.elapsed[0]):
                continue
            relative += 1
            pixels = areas()[row.token] if scale else trial.AREA
            if 4 * sum(x) * trial.AREA > 3 * sum(twice) * pixels:
                continue
            total += 1
            met = sum(
                1 << j for j, v in enumerate(x) if 4 * v * trial.AREA <= 3 * twice[j] * pixels
            )
            for mask in range(8):
                entries[mask] += int(mask & met == mask)
        if total != entries[0]:
            raise ValueError("Inconsistent total count")
        result[a] = (correct, relative, tuple(entries))
    return result


def assignment(plan):
    return tuple(plan.rule.lookup(i) for i in range(8))


def judge(plan, tally, n, k, guards):
    choices = assignment(plan)
    # Inspect each combination of deadlines and every nonempty proper subset.
    checks = []
    valid = True
    for j, a in enumerate(choices):
        valid = valid and guards[a] and tally[a][0] == n
        checks.append(tally[a][2][j])
        for e in pilot.subsets(a):
            if e != a:
                checks.append(tally[e][0] - tally[e][2][j])
    least = min(checks)
    default = plan.rule.default
    rel = tally[default][1]
    return {
        "valid": valid,
        "minimum": least,
        "pass_all": valid and least >= k,
        "relative": rel,
        "default_job": tally[default][2][0],
        "default_all": tally[default][2][-1],
        "relative_ok": rel >= k and tally[default][0] == n and guards[default],
    }


def cross(plan, rows, tally, guards, k):
    counts, valid = (
        order_rule.summarize(plan, rows, guards) if plan.rule.width == 3 else ((), False)
    )
    measured = judge(plan, tally, len(rows), k, guards)
    target = minimal.Target(plan.limits, (0, 1))
    explicit = pc.Counts(rows, target, plan.arms[1:])
    answers = (
        measured["pass_all"],
        valid and min(counts) >= k,
        explicit.confirms(assignment(plan), k, guards),
        deadlines.Panel(plan, rows, guards).complete(k),
    )
    if len(set(answers)) != 1 or min(counts) != measured["minimum"] or measured["valid"] != valid:
        raise ValueError("Different decisions on the eight masks")
    return measured


def assessment(plan, panels, guards):
    result = {}
    for panel in ASSESS:
        sides = []
        for rows, tally in panels[panel]:
            n = len(rows)
            k = n // 2 + 1
            judged = (
                judge(plan, tally, n, k, guards)
                if panel == "large"
                else cross(plan, rows, tally, guards, k)
            )
            sides.append(judged)
        result[panel] = {
            "sides": sides,
            "both": all(s["pass_all"] for s in sides),
            "relative": all(s["relative_ok"] for s in sides),
        }
    return result


def tabulate(item):
    # Cache each actual comparison across procedures using the same nomination.
    trials = {}
    for a, observed in item.actions.items():
        arms = (0, *pilot.subsets(a))
        fresh = votes(observed.rows, item.ref.twice, arms)
        compare = {}
        for panel in ASSESS:
            source = "large" if panel == "absolute" else panel
            sides = observed.panels[source]
            for x, y in zip(*sides, strict=True):
                if x.token != y.token or x.order[0] != 0 or x.order != y.order[::-1]:
                    raise ValueError("Missing reversed reassessment")
            compare[panel] = [
                (rows, votes(rows, item.ref.twice, arms, scale=panel == "large")) for rows in sides
            ]
        trials[a] = fresh, compare
    return trials


def decision(item, name, data):
    t = item.signals[name]
    sham = item.spec["group"] == "sham"
    timely = t is not None and t > item.spec["m"] and not sham
    result = {
        "signal": t,
        "timely": timely,
        "early": t is not None and not timely,
        "lag": t - item.spec["m"] if timely else None,
        "monitor": 16 + (1 if name == "two" else 2) * (t or 24),
        "order": list(item.rankings.get(name, ())),
        "issued": False,
        "opposite": False,
        "cost": 0,
    }
    if timely != bool(result["order"]):
        raise ValueError("Incorrect prefix at nomination")
    if not timely:
        return result
    result["cost"] = 12 if name in trial.SHORT else 21
    if name not in item.plans:
        return result
    plan = item.plans[name]
    a = plan.rule.default
    observed = item.actions[a]
    fresh, tests = data[a]
    decision = cross(plan, observed.rows, fresh, observed.guards, plan.design.k)
    if name not in ("two", "ordinary"):
        report = serial.confirm(plan, t, observed.rows, observed.guards, observed.choices)
        if decision["pass_all"] != (report.level > 0):
            raise ValueError("Serial decision changed")
        result.update(opposite=report.level == 2, opposite_k=report.design.opposite)
    elif plan.design.k != (10 if len(observed.rows) == 13 else 18):
        raise ValueError("Different iid cutoff")
    result.update(
        mask=a,
        issued=decision["pass_all"],
        fresh=decision,
        k=plan.design.k,
        cost=plan.cost,
        n=plan.design.n,
        policy=list(assignment(plan)),
        assessment=assessment(plan, tests, observed.guards),
    )
    return result


def summary(item, doc):
    table = tabulate(item)
    cost = Counter()
    for phase, obs in doc["entries"]:
        cost[phase] += len(obs[1])
    if cost["confirm"] != 52 * len(item.actions):
        raise ValueError("Incomplete tests")
    procedures = {name: decision(item, name, table) for name in trial.RULES}
    return {
        "spec": item.spec,
        "prices": list(item.ref.twice),
        "positions": sum(doc["bits"][:24]),
        "choices": len(doc["bits"]),
        "timing": [int(item.ref.vote(x, y)) for x, y in item.monitor],
        "calls": dict(cost),
        "actions": sorted(item.actions),
        "procedures": procedures,
    }


def supported(info, panel):
    if not info["issued"]:
        return False
    tests = info["assessment"]
    if panel == "both":
        return all(tests[key]["both"] for key in ("bsds", "large"))
    return tests[panel]["both"]


def outcomes(rows, name):
    records = [r["procedures"][name] for r in rows]
    complete = [i for i in records if "mask" in i]
    timely = [v for v in records if v["timely"]]
    issued = [v for v in records if v["issued"]]
    either = [v for v in issued if v["opposite"]]
    info = {
        "early": sum(v["early"] for v in records),
        "timely": len(timely),
        "silent": sum(v["signal"] is None for v in records),
        "median_lag": median(v["lag"] for v in timely) if timely else None,
        "monitor": sum(v["monitor"] for v in records),
        "cost": sum(v["cost"] for v in records),
        "nominated": len(complete),
        "pairs": sum(v["mask"].bit_count() == 2 for v in complete),
        "issued": len(issued),
        "opposite": len(either),
    }
    panels = {}
    for panel in ASSESS:

        def stage(row, field, panel=panel):
            k = 101 if panel == "bsds" else 51
            return all(x[field] >= k for x in row["assessment"][panel]["sides"])

        supported_cases = [v for v in issued if supported(v, panel)]
        panels[panel] = {
            "both": len(supported_cases),
            "first": sum(i["assessment"][panel]["sides"][0]["pass_all"] for i in issued),
            "last": sum(i["assessment"][panel]["sides"][1]["pass_all"] for i in issued),
            "smaller": sum(len(set(i["policy"])) > 1 for i in supported_cases),
            "output_ok": sum(
                all(x["valid"] for x in i["assessment"][panel]["sides"]) for i in issued
            ),
            "strong": sum(supported(i, panel) for i in either),
            "relative": sum(i["assessment"][panel]["relative"] for i in issued),
            "job": sum(stage(i, "default_job") for i in issued),
            "all_stages": sum(stage(i, "default_all") for i in issued),
        }
    info["tests"] = panels
    info["two_sizes"] = sum(supported(i, "both") for i in issued)
    info["both_strong"] = sum(supported(i, "both") for i in either)
    if rows[0]["spec"]["group"] == "mixed":
        primary = joint = within = 0
        for row, r in zip(rows, records, strict=True):
            if not r["timely"]:
                continue
            truth = 7 ^ row["spec"]["installed"]
            order = r["order"]
            primary += int(bool(truth & (1 << order[0])))
            joint += int(sum(1 << j for j in order[: truth.bit_count()]) == truth)
            within += int(truth & (1 << order[-1]) == 0)
        info["membership"] = {"first": primary, "all_in_top_two": within, "exact_set": joint}
    return info


def gains(rows, left, right):
    differences = {}
    for panel in (*ASSESS, "both"):
        d = Counter()
        for r in rows:
            x, y = (supported(r["procedures"][k], panel) for k in (left, right))
            if x != y:
                d["gain" if x else "loss"] += 1
        differences[panel] = {"gain": d["gain"], "loss": d["loss"]}
    return differences


def group(data):
    calls = Counter()
    for r in data:
        calls.update(r["calls"])
    return {
        "rows": len(data),
        "bit_count": sum(r["choices"] for r in data),
        "paired_live_last": sum(r["positions"] for r in data),
        "calls": dict(calls),
        "procedures": {name: outcomes(data, name) for name in trial.RULES},
        "serial_minus": {
            name: gains(data, "serial", name) for name in trial.RULES if name != "serial"
        },
    }


def run(out, verify):
    path = out / AUDIT
    src = (summary(item, doc) for item, doc in trial.stream(out))
    if verify:
        with gzip.open(path, "rt") as f:
            for item, line in zip(src, f, strict=True):
                if item != json.loads(line):
                    raise ValueError("Different per-release decision")
    else:
        trial.original.save(path, src)
    with gzip.open(path, "rt") as f:
        rows = list(map(json.loads, f))
    if len(rows) != 180 or len({r["spec"]["index"] for r in rows}) != 180:
        raise ValueError("Different deployment set")
    report = {
        name: group([r for r in rows if r["spec"]["group"] == name])
        for name in trial.original.GROUPS
    }
    for k, item in report.items():
        z = item["procedures"]["serial"]
        print(k, item["rows"], z["timely"], z["issued"], *(z["tests"][t]["both"] for t in ASSESS))
    path = out / "study.json"
    if verify:
        if json.loads(path.read_text()) != report:
            raise ValueError("Different transfer results")
    else:
        with path.open("x") as f:
            json.dump(report, f, indent=2, allow_nan=False)
            f.write("\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/serial-images"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    run(args.out, args.verify)
