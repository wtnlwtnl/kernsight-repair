"""Reassess two nested lookup repairs, including object lifetime and upstream behavior."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median

import deadline_study as ds
import lookup_runtime as rt
import lookup_trial as trial

from kernsight import jobs, minimal, monitor, pilot
from kernsight.policy_controls import Counts

PASSES = [["setup", "passed"], ["call", "passed"], ["teardown", "passed"]]
EXPECTED = [[1, 2], [1], [1, 2], [1, 2], [1]]


def passing(record):
    if "failure" in record:
        return set()
    cases = set(record["collected"])
    if len(cases) != len(record["collected"]) or set(record["reports"]) - cases:
        raise ValueError("Missing or duplicated test identities")
    return {name for name, obs in record["reports"].items() if obs == PASSES}


def behavior(rows):
    def get(phase, role):
        return [rows[phase, "", i][role] for i in range(2)]

    live = get("suite", "installed")
    if any(r.get("errors") != 0 or r.get("exit") not in (0, 1) for r in live):
        raise ValueError("Inconclusive installed suite")
    stable = set.intersection(*map(passing, live))
    if not stable or any(
        not any(name.startswith(path + "::") for name in stable) for path in rt.PANEL
    ):
        raise ValueError("At least one stable witness required per module")
    details = {}
    for name in rt.ALL:
        sessions = get("suite", name)
        probes = get("probe", name)
        passed = list(map(passing, sessions))
        losses = [sorted(stable - p) for p in passed]
        complete = all(
            r.get("errors") == 0 and r.get("exit") in (0, 1) for r in sessions
        ) and not any(losses)
        lookups = all(p.get("empty") is True and p.get("order") == EXPECTED for p in probes)
        released = all(p.get("alive") == [0, 0] for p in probes)
        details[name] = {
            "tests": [len(s.get("collected", ())) for s in sessions],
            "passed": list(map(len, passed)),
            "new_passes": [sorted(p - stable) for p in passed],
            "lost": losses,
            "unstable": sorted(passed[0] ^ passed[1]),
            "reached": [p.get("alive") for p in probes],
            "fixed_layout": lookups,
            "released": released,
            "saw_new_file": [p.get("mutable") == [1, 2, 3] for p in probes],
            "guard": complete and lookups and released,
        }
    if not details["installed"]["guard"]:
        raise ValueError("Missing behavior on the installation")
    return {
        "stable": len(stable),
        "non_witness": sorted((set(live[0]["collected"]) | set(live[1]["collected"])) - stable),
        "arms": details,
    }


def observations(rows, layout):
    roster = rows["monitor", layout, 0]["previous"]["order"]

    def unpack(record):
        if "failure" in record:
            raise ValueError("Incomplete timing panel. Keep the failed request.")
        c, t, total = record["ns"]
        if any(type(v) is not int or v <= 0 for v in (c, t, total)) or c + t > total:
            raise ValueError("Bad phase times")
        return (c, t), (record["correct"] is True and record["order"] == roster)

    obs = []
    for i in range(trial.PHASES[0][1]):
        (record,) = rows["monitor", layout, i].values()
        stages, ok = unpack(record)
        if not ok:
            raise ValueError("Monitoring test failure")
        obs.append(jobs.Observation(stages, (1, 1)))
    series = monitor.Stream.from_records(obs)

    def block(phase, i, ticket):
        elapsed, checked = {}, {}
        for role, answer in rows[phase, layout, i].items():
            j = rt.ALL.index(role)
            elapsed[j], checked[j] = unpack(answer)
        return pilot.Block(ticket, tuple(elapsed), elapsed, checked)

    data = [
        [block(phase, i, offset * 100 + i) for i in range(count)]
        for offset, (phase, count) in enumerate(trial.PHASES[1:])
    ]
    return series, *data


def tight_hits(group, j, base):
    # Highest level in the 20-point box. The medians may be half-nanoseconds.
    twice = tuple(int(float(v) * 2) for v in base)
    return sum(
        block.valid[j]
        and 5 * sum(block.elapsed[j]) < 3 * sum(block.elapsed[0])
        and all(20 * t <= 13 * ref for t, ref in zip(block.elapsed[j], twice, strict=True))
        for block in group
    )


def timing(rows, layout, checks):
    series, screen, fresh, held = observations(rows, layout)
    rank = (0, 1)
    target = minimal.Target(tuple(map(float, 1.5 * series.expected[0])), rank)
    status = {i: checks["arms"][name]["guard"] for i, name in enumerate(rt.ALL)}
    alarm = series.first("combined", "contract", 1)
    timely = alarm is not None and alarm >= trial.CHANGE
    candidate, fixed = ds.decision([*screen, *fresh], target, rank, status, False)
    raw, raw_plan = ds.decision([*screen, *fresh], target, rank, dict.fromkeys(status, True), False)
    if fixed != raw_plan:
        raise ValueError("Behavior results changed selection")
    summary = {
        "alarm": alarm,
        "timely": timely,
        "first_total": series.first("aggregate", "contract", 1),
        "reference_ms": (series.expected[0] / 1e6).tolist(),
        "limits_ms": [v / 1e6 for v in target.limits],
        "decision": candidate if timely else None,
        "marked": candidate,
        "without_guards": raw,
    }
    for label, group in (("pilot", screen), ("confirm", fresh), ("assessment", held)):
        counts = Counts(group, target, tuple(a for a in group[0].order if a))
        stats = {}
        for j in sorted(group[0].order):
            arm = rt.ALL[j]
            times = [b.elapsed[j] for b in group]
            stats[arm] = {
                "collect_ms": median(t[0] for t in times) / 1e6,
                "test_ms": median(t[1] for t in times) / 1e6,
                "sum_ms": median(map(sum, times)) / 1e6,
                "main_ms": median(
                    rows["assess" if label == "assessment" else label, layout, i][arm]["ns"][2]
                    for i in range(len(group))
                )
                / 1e6,
                "valid": sum(r.valid[j] for r in group),
                "tight_hits": tight_hits(group, j, series.expected[0]),
                "hits": list(counts.table[j].hits) if j else [0] * 4,
            }
        summary[label] = stats
    if fixed:
        if fixed.design.n != len(fresh) or fixed.design.k != 12:
            raise ValueError("Changed confirmation budget")
        summary.update(ds.assessment(fixed, held, status, candidate["level"]))
    return summary


def analyze(out):
    _, rows = trial.read(out)
    checks = behavior(rows)
    return {
        "checks": checks,
        "launches": sum(len(r) for r in rows.values()),
        "layouts": {k: timing(rows, k, checks) for k in rt.LAYOUTS},
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/lookup"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    data = analyze(args.out)
    target = args.out / "study.json"
    if args.verify:
        if json.loads(target.read_text()) != data:
            raise ValueError("Recomputed lookup decisions differ")
    else:
        target.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    print(data["checks"]["stable"], "stable passes", data["launches"], "processes")
    for name, row in data["layouts"].items():
        print(name, row["alarm"], row["decision"], row.get("held_level"))


if __name__ == "__main__":
    main()
