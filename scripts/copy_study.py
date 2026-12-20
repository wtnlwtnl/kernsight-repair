"""Check every deadline choice for two phases in one optimization, on saved launches."""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from statistics import median

from kernsight import deadlines, immediate, jobs, monitor, neutral, policy_controls, serial, shadow

if __package__:
    from . import copy_trial as trial
else:
    import copy_trial as trial

ARMS = trial.ALL
LABEL = trial.build.ARMS
MASKS = range(8)


def audit(rows, caps, guards):
    """Count each subset even when another edit could replace it."""
    n = len(rows)
    actions = rows[0].elapsed.keys()
    if 0 not in actions or any(x.elapsed.keys() != actions for x in rows):
        raise ValueError("Mismatched panels")
    hits = {}
    for a in sorted(actions):
        if a == 0:
            continue
        values = [0 for _ in MASKS]
        valid = 0
        for row in rows:
            c, x = row.elapsed[0], row.elapsed[a]
            if not row.valid[a]:
                continue
            valid += 1
            if 5 * sum(x) >= 4 * sum(c) or sum(x) > sum(caps):
                continue
            for mask in MASKS:
                if all(
                    not mask & (1 << j) or time <= b
                    for j, (time, b) in enumerate(zip(x, caps, strict=True))
                ):
                    values[mask] += 1
        hits[a] = (valid, values)
    votes = {}
    for a, (valid, v) in hits.items():
        weaker = [b for b in ARMS[1:] if b != a and b & a == b]
        votes[a] = [
            min([v[m], *(hits[b][0] - hits[b][1][m] for b in weaker)])
            if guards[a] and valid == n
            else 0
            for m in MASKS
        ]
    return {
        "n": n,
        "hits": {LABEL[a]: v[1] for a, v in hits.items()},
        "valid": {LABEL[a]: v[0] for a, v in hits.items()},
        "votes": {LABEL[a]: v for a, v in votes.items()},
        "majority": [[a for a, v in votes.items() if 2 * v[m] > n] for m in MASKS],
        "median_ns": {
            LABEL[a]: [median(items) for items in zip(*(x.elapsed[a] for x in rows), strict=True)]
            for a in sorted(actions)
        },
        "median_total_ns": {
            LABEL[a]: median(sum(x.elapsed[a]) for x in rows) for a in sorted(actions)
        },
    }


def minimum(counts, mapping):
    return min(counts["votes"][LABEL[a]][m] for m, a in zip(MASKS, mapping, strict=True))


def alternative(plan, mapping):
    if len(mapping) != len(MASKS) or mapping[-1] != plan.rule.default:
        raise ValueError("Changed pilot nominee")
    differing = [i for i in MASKS if mapping[i] != mapping[-1]]
    if differing:
        j = max(differing, key=int.bit_count)
        edits = ((j, mapping[j]),)
    else:
        edits = ()
    rule = deadlines.Rule(3, mapping[-1], edits)
    if any(mapping[m] != rule.lookup(m) for m in MASKS):
        raise ValueError("Expected at most one switch")
    return replace(plan, rule=rule)


def monitor_info(e):
    ref = shadow.Reference.from_times(e.warm)
    ordinary = monitor.Stream.from_records(
        [jobs.Observation(x, trial.COUNTS) for x in [*e.warm, *(p for p, _ in e.pairs)]]
    )
    two = ordinary.first("combined", "contract", 1)
    signs = [neutral.sign(ref, x, y) for x, y in e.pairs]
    watch = immediate.Watch()
    for y in signs:
        if watch.add(y):
            break
    binary = next(
        (
            t
            for t in range(8, 25)
            if signs[t - 8 : t] == [1] * 8 or t >= 11 and signs[t - 11 : t].count(1) >= 10
        ),
        None,
    )
    if binary != e.alarm:
        raise ValueError("Different serial alert")

    def one(t):
        return {
            "t": t,
            "status": "silent" if not t else "early" if t <= e.m else "timely",
            "delay": t - e.m if t and t > e.m else None,
        }

    series = {
        "serial": one(binary),
        "two": one(two - 15 if two is not None else None),
        "immediate": one(watch.alarm.position if watch.alarm else None),
    }
    return {
        "alarms": series,
        "signs": "".join({0: ".", 1: "+", -1: "-"}[x] for x in signs),
        "limits_ns": list(e.target.limits),
        "flip_count": sum(e.bits),
        "rank": [LABEL[1 << k] for k in e.rank] if e.alarm else [],
        "serial_calls": 16 + 2 * (e.alarm or 24),
    }


def clock_summary(case):
    warm = [wall for tag, _, _, _, wall in case.calls if tag == "warm"]
    launch_cap = 1.5 * median(warm)
    # Assessment sides are distinguished by the first arm, independently
    # of which shuffled order happened to run first.
    after = [row for row in case.calls if row[0] == "assess"]
    slots = [[], []]
    for i in range(0, len(after), 4):
        block = after[i : i + 4]
        if (
            len(block) != 4
            or len({x[1] for x in block}) != 1
            or {x[2] for x in block} != set(ARMS)
        ):
            raise ValueError("Wrong assessment panel")
        bit = int(block[0][2] != 0)
        expected = case.held[bit][len(slots[bit])]
        if (
            tuple(x[2] for x in block) != expected.order
            or expected.token != block[0][1]
            or expected.order[3 * bit] != 0
        ):
            raise ValueError("Assessment order differs")
        slots[bit].append({x[2]: (x[3], x[4]) for x in block})
    if [len(z) for z in slots] != [20, 20]:
        raise ValueError("Missing assessment order")
    orders = []
    for group in slots:
        by_arm = {}
        for a in ARMS:
            ns = [d[a][1] for d in group]
            internal = [sum(d[a][0][1]) for d in group]
            ratio = [
                (sum(d[0][0][1]) - t) / sum(d[0][0][1])
                for t, d in zip(internal, group, strict=True)
            ]
            by_arm[LABEL[a]] = {
                "median_elapsed_ns": median(ns),
                "median_ns": median(internal),
                "median_saving": median(ratio),
                "control_ns": [median(sum(d[a][0][j]) for d in group) for j in (0, 2)],
                "elapsed_cap": sum(t <= launch_cap for t in ns),
                "elapsed_job": sum(
                    5 * t < 4 * d[0][1] and t <= launch_cap for t, d in zip(ns, group, strict=True)
                ),
                "internal_saving": sum(
                    5 * t < 4 * sum(d[0][0][1]) for t, d in zip(internal, group, strict=True)
                ),
            }
        lead = "tie"
        if by_arm["S"]["median_saving"] != by_arm["L"]["median_saving"]:
            lead = max(("S", "L"), key=lambda k: by_arm[k]["median_saving"])
        orders.append(
            {
                "by_arm": by_arm,
                "leader": lead,
                "top_rank_matches": LABEL[1 << case.rank[0]] == lead if case.alarm else None,
            }
        )
    return {"limit_ns": launch_cap, "orders": orders}


def compare(e, counts, tests):
    proposals = policy_controls.proposals(e.screen, e.target, e.rank, allow_open=False)
    out = {}
    for key in ("fixed", "switch", "boundary"):
        mapping = proposals[key]
        if not mapping:
            continue
        base = e.proposed if key == "boundary" else alternative(e.proposed, mapping)
        if tuple(base.rule.lookup(j) for j in MASKS) != mapping:
            raise ValueError("Pilot choices disagree")
        later = [minimum(row, mapping) for row in tests] if len(tests) == 2 else []
        row = out[key] = {
            "mapping": list(mapping),
            "assessment": later,
            "issued": False,
            "supported": False,
        }
        p = serial.prepare(base, e.alarm) if e.alarm else None
        if not p or counts is None or len(e.confirmation) != p.design.n:
            row["unavailable"] = "no confirmation"
            continue
        report = serial.confirm(p, e.alarm, e.confirmation, e.guards, e.choices)
        actual = minimum(counts, mapping)
        cutoff = report.design.average
        if (actual >= cutoff) != (report.level > 0) or (actual >= report.design.opposite) != (
            report.level == 2
        ):
            raise ValueError("Decision differs from direct enumeration")
        issued = e.alarm > e.m and report.level > 0
        row.update(
            cutoff=cutoff,
            minimum=actual,
            opposite_k=report.design.opposite,
            issued=issued,
            opposite=issued and report.level == 2,
            supported=issued and len(later) == 2 and min(later) >= 11,
        )
    return out


def analyze(case):
    info = {
        "name": case.name,
        "m": case.m,
        "calls": len(case.calls),
        "failure": case.failure,
        "process_ns": sum(x[-1] for x in case.calls),
        "guard": {LABEL[a]: ok for a, ok in case.guards.items()},
    }
    if case.target is None:
        return info
    info.update(monitor_info(case))
    if len(case.screen) != 3:
        return info
    caps = case.target.limits
    info["pilot"] = audit(case.screen, caps, case.guards)
    complete = case.plan and len(case.confirmation) == case.plan.design.n
    panel = audit(case.confirmation, caps, case.guards) if complete else None
    info["confirmation"] = panel
    info["decision_calls"] = (
        0 if not case.alarm else 12 + sum(len(row.order) for row in case.confirmation)
    )
    tests = []
    if all(len(r) == 20 for r in case.held):
        tests = [audit(r, caps, case.guards) for r in case.held]
        info["clock"] = clock_summary(case)
        info["assessment"] = tests
        info["both"] = [
            sorted(set(x) & set(y)) for x, y in zip(*(d["majority"] for d in tests), strict=True)
        ]
        info["extremes"] = {str(m): info["both"][m] for m in (0, 1, 4, 5)}
    info["methods"] = compare(case, panel, tests) if case.proposed else {}
    return info


def study(out):
    cases = [analyze(c) for c in trial.stream(out)]
    if [x["name"] for x in cases] != [k for k, m in trial.schedule()]:
        raise ValueError("Changed condition order")
    return {"conditions": cases, "launches": sum(x["calls"] for x in cases)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=trial.build.WORK)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    data = study(args.out)
    dest = args.out / "study.json"
    if args.verify:
        if data != json.loads(dest.read_bytes()):
            raise ValueError("Changed timing evidence")
    else:
        with dest.open("x") as f:
            json.dump(data, f, indent=2, sort_keys=True, allow_nan=False)
            f.write("\n")
    for case in data["conditions"]:
        print(
            case["name"],
            case["calls"],
            case["failure"],
            case.get("alarms"),
            case.get("methods", {}).get("boundary"),
            case.get("extremes"),
        )
    print("launched", data["launches"])
