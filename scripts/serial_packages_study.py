"""Count the first alarm, nominal confirmation and both assessment orders on 32 workloads."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import serial_packages as trial

from kernsight import deadlines, jobs, monitor, serial, shadow
from kernsight import policy_controls as pc

METHODS = ("serial", "run", "ordinary_two", "ordinary_run", "priced_two")
GROUPS = ("high", "near")


def alarms(case):
    watch = serial.Watch()
    consecutive = shadow.Watch()
    reference = shadow.Reference.from_times(case.warm)
    votes = []
    for _, live, old in case.monitor:
        v = reference.vote(live, old)
        votes.append(v)
        consecutive.add(v)
        if watch.alarm is None:
            watch.add(v)
    stream = monitor.Stream.from_records(
        [
            jobs.Observation(ns, (1, 1))
            for ns in [*case.warm, *(live for _, live, _ in case.monitor)]
        ]
    )
    t = stream.first("combined", "contract", 1)
    two = t - 15 if t is not None else None
    run = consecutive.first[8]
    return {
        "serial": watch.alarm,
        "run": run,
        "ordinary_two": two,
        "ordinary_run": run,
        "priced_two": two,
    }, votes


def complete(plan, target, rows, guards, k):
    stats = deadlines.Panel(plan, rows, guards)
    actual = stats.complete(k)
    explicit = pc.Counts(rows, target, plan.arms[1:])
    choices = tuple(plan.rule.lookup(j) for j in range(4))
    if explicit.confirms(choices, k, guards) != actual:
        raise ValueError("Mask enumeration disagrees with boundary test")
    return actual


def timing(case):
    values = defaultdict(lambda: defaultdict(list))
    for phase, arm, total in case.times:
        values[phase][arm].append(total)
    stats = Counter()
    for before, after in case.clocks:
        if before and after:
            stats["coverage"] += 1
            stats.update({k: v - before[k] for k, v in after.items()})
    return {
        "medians": {p: {a: median(ns) for a, ns in arms.items()} for p, arms in values.items()},
        "elapsed": case.elapsed,
        "clocks": dict(stats),
    }


def analyze(case):
    result = {
        "calls": case.launches,
        "errors": case.failures,
        "m": case.change,
        "runtime": timing(case),
        "plans": {},
        "choices": None,
        "held": [],
        "flips_last": sum(b for b, _, _ in case.monitor),
    }
    if any(f[1] in ("warm", "monitor") for f in case.failures):
        return result
    starts, votes = alarms(case)
    result.update(votes="".join(str(int(x)) for x in votes), limits=list(case.target.limits))
    trial_ready = bool(case.plan and serial.size(case.plan.rule))
    if trial_ready:
        plan = case.plan
        guards = dict.fromkeys(plan.arms, True)
        result["choices"] = [plan.rule.lookup(i) for i in range(4)]
        result["held"] = [
            all(row is not None for row in rows) and complete(plan, case.target, rows, guards, 11)
            for rows in case.assessment
        ]
        result["confirm_last"] = sum(i.bit for i in case.choices)
        result["n"] = len(case.choices)
    for method, t in starts.items():
        early = t is not None and t <= case.change
        timely = t is not None and not early
        out = result["plans"][method] = {
            "alarm": t,
            "early": early,
            "timely": timely,
            "delay": t - case.change if timely else None,
            "monitor_calls": 16 + (24 if t is None else t) * (1 if method.endswith("two") else 2),
            "decision": 0,
            "issued": False,
            "strong": False,
            "supported": False,
            "supported_strong": False,
        }
        if not timely or method == "priced_two" and t < 8:
            continue
        out["decision"] = 12
        if not trial_ready:
            continue
        out["decision"] = 64
        if any(row is None for row in case.rows):
            continue
        fresh = serial.prepare(plan, max(t, 8))
        report = serial.confirm(fresh, max(t, 8), case.rows, guards, case.choices)
        out["decision"] = fresh.cost
        if method.startswith("ordinary"):
            k = 10 if len(case.rows) == 13 else 18
        else:
            k = report.design.average
            out["strong"] = report.level == 2
            out["m_star"] = report.design.opposite
        out["k"] = k
        out["issued"] = complete(plan, case.target, case.rows, guards, k)
        out["supported"] = out["issued"] and all(result["held"])
        out["supported_strong"] = out["strong"] and all(result["held"])
        if not method.startswith("ordinary") and out["issued"] != (report.level > 0):
            raise ValueError("Disagreement with serial report")
        if fresh.cost != 64:
            raise ValueError("Unexpected call count")
    return result


def summarize(cases):
    if len(cases) != 16:
        raise ValueError("Missing group member")
    kept = [z for z in cases if "errors" in z]
    ready = [r for r in kept if r["choices"] is not None]
    methods = {}
    for method in METHODS:
        available = [r["plans"][method] for r in kept if method in r["plans"]]
        delays = [r["delay"] for r in available if r["timely"]]
        methods[method] = {
            "early": sum(r["early"] for r in available),
            "timely": len(delays),
            "delay_median": median(delays) if delays else None,
            "silent": sum(r["alarm"] is None for r in available),
            "before_eight": sum(r["alarm"] is not None and r["alarm"] < 8 for r in available),
            "nominees": sum(r["decision"] == 64 for r in available),
            "pairs": sum(
                r["plans"][method]["decision"] == 64 and r["choices"][-1] == 3 for r in ready
            ),
            **{
                k: sum(r[k] for r in available)
                for k in (
                    "decision",
                    "monitor_calls",
                    "issued",
                    "strong",
                    "supported",
                    "supported_strong",
                )
            },
        }
    return {
        "total": len(cases),
        "eligible": len(kept),
        "failed": sum(bool(r["errors"]) for r in kept),
        "launches": sum(r["calls"] for r in kept),
        "tested": len(ready),
        "paired": sum(r["choices"][-1] == 3 for r in ready),
        "both": sum(all(r["held"]) for r in ready),
        "first": sum(r["held"][0] for r in ready),
        "last": sum(r["held"][1] for r in ready),
        "alarms": methods,
    }


def study(out, results):
    original = trial.panel(results)[2]["projects"]
    data = {
        k: {
            "group": r["group"],
            "status": r["status"],
            "earlier": r.get("complete_supported", False),
        }
        for k, r in original.items()
    }
    for trial_case in trial.stream(out, results):
        data[trial_case.name].update(analyze(trial_case))
    return {
        "packages": data,
        "groups": {g: summarize([v for v in data.values() if v["group"] == g]) for g in GROUPS},
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/serial-packages"))
    cli.add_argument("--results", type=Path, default=Path("results"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    result = study(args.out, args.results)
    path = args.out / "study.json"
    if args.verify:
        if result != json.loads(path.read_text()):
            raise ValueError("Different serial package outcomes")
    else:
        with path.open("x") as f:
            json.dump(result, f, indent=2, sort_keys=True, allow_nan=False)
            f.write("\n")
    for g, v in result["groups"].items():
        print(g, v["launches"], v["alarms"]["serial"])
