"""Recheck mutation behavior, object lifetime, timing and repair choices."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from statistics import median

import deadline_study as ds
import lookup_study as original
import refresh_trial as trial

from kernsight import jobs, minimal, monitor, pilot
from kernsight.policy_controls import Counts

EXPECTED = {
    "empty_branch": [1],
    "add_ancestor": [1, 2],
    "add_leaf": [1, 2, 3],
    "inner_dir": [1, 2, 3],
    "cut": [3],
    "disabled": [],
    "restored": [1, 2, 3],
    "remove_ancestor": [1, 3],
    "remove_leaf": [1],
    "left": [1, 10],
    "right": [1, 20],
    "link_left": [1, 10],
    "link_right": [1, 20],
    "gone": [1],
    "back": [1, 3],
    "relative": [1, 3],
    "after_eviction": [1, 3],
}
WIDE = [[1, 100 + j] for j in range(260)] + [[1, 100]]
OUTSIDE = [[1, 10], [1, 20]]


def compatibility(meta, lookup):
    earlier = json.loads((lookup / "machine.json").read_text())
    if (
        earlier["version"] != meta["python"]
        or earlier["build"]["tests"] != meta["overlay"]["tests"]
        or any(
            earlier["build"]["builds"][k] != meta["overlay"]["builds"][k]
            for k in ("previous", "installed", "D")
        )
    ):
        raise ValueError("Different historical tree, installation or reference repair")


def changed_checks(output):
    """List failed gates separately from the out-of-domain directory alias."""
    if "failure" in output:
        return {"failed": ["worker"], "directory": "unknown"}
    actual = output.get("live", {})
    missed = [
        k
        for k in sorted(set(actual) | set(EXPECTED))
        if k not in EXPECTED or actual.get(k) != EXPECTED[k]
    ]
    if output.get("capacity") != WIDE:
        missed.append("eviction")
    extra = output.get("retarget_directory")
    if not isinstance(extra, list) or len(extra) != 2:
        missed.append("incomplete")
    return {"failed": missed, "directory": extra}


def behavior(rows, *, protocol=trial):
    def samples(phase, arm):
        return [rows[phase, "", i][arm] for i in (0, 1)]

    controls = samples("suite", "installed")
    stable = set.intersection(*(original.passing(v) for v in controls))
    if not stable or any(
        not any(x.startswith(name + "::") for x in stable) for name in protocol.rt.PANEL
    ):
        raise ValueError("Expected a stable behavioral witness per module")
    outputs = {}
    for role in protocol.ALL:
        suites = samples("suite", role)
        probes = samples("probe", role)
        live = [changed_checks(x) for x in samples("mutation", role)]
        lost = [sorted(stable - original.passing(x)) for x in suites]
        ok = (not any(lost)) and all(
            x.get("errors") == 0 and x.get("exit") in (0, 1) for x in suites
        )
        ordered = all(
            p.get("empty") is True and p.get("order") == original.EXPECTED for p in probes
        )
        released = all(p.get("alive") == [0, 0] for p in probes)
        late = all(p.get("mutable") == [1, 2, 3] for p in probes)
        outputs[role] = {
            "tests": [len(x.get("collected", [])) for x in suites],
            "passed": [len(original.passing(x)) for x in suites],
            "lost": lost,
            "observed": live,
            "alive": [p.get("alive") for p in probes],
            "released": released,
            "ordered": ordered,
            "late": late,
            "guard": (ok and ordered and released and late and not any(r["failed"] for r in live)),
        }
    control = outputs["installed"]
    if not control["guard"] or any(x["directory"] != OUTSIDE for x in control["observed"]):
        raise ValueError("Missing behavior on the unmodified installation")
    return {"stable": len(stable), "outcomes": outputs}


def panel(rows, layout, *, protocol=trial):
    first = rows["monitor", layout, 0]["previous"]
    roster = first.get("order", "")
    if not re.fullmatch("[0-9a-f]{64}", roster):
        raise ValueError("Missing test roster")

    def unpack(record):
        if "failure" in record:
            raise ValueError("Incomplete timing panel")
        c, t, total = record["ns"]
        if any(type(v) is not int or v <= 0 for v in (c, t, total)) or c + t > total:
            raise ValueError("Invalid intervals")
        return (c, t), record["correct"] is True and record["order"] == roster

    history = []
    tickets = {}
    for phase, i, group, seed, _ in protocol.schedule():
        if group == layout:
            tickets[phase, i] = seed
    phases = protocol.historical.PHASES
    if len(set(tickets.values())) != sum(n for _, n in phases):
        raise ValueError("Incomplete or overlapping requests")
    for i in range(phases[0][1]):
        (answer,) = rows["monitor", layout, i].values()
        ns, good = unpack(answer)
        if not good:
            raise ValueError("Monitoring invocation changed test status")
        history.append(jobs.Observation(ns, (1, 1)))

    def point(phase, i):
        elapsed, valid = {}, {}
        for role, v in rows[phase, layout, i].items():
            pos = protocol.ASSESS.index(role)
            elapsed[pos], valid[pos] = unpack(v)
        return pilot.Block(tickets[phase, i], tuple(elapsed), elapsed, valid)

    return monitor.Stream.from_records(history), *(
        [point(phase, i) for i in range(n)] for phase, n in phases[1:]
    )


def timing(rows, layout, outcomes, *, protocol=trial):
    series, screen, fresh, held = panel(rows, layout, protocol=protocol)
    alarm = series.first("combined", "contract", 1)
    timely = alarm is not None and alarm >= protocol.historical.CHANGE
    target = minimal.Target(tuple(map(float, 1.5 * series.expected[0])), (0, 1))
    guard = {i: outcomes[k]["guard"] for i, k in enumerate(protocol.ASSESS)}
    decision, plan = ds.decision(screen + fresh, target, (0, 1), guard, False)
    raw, other = ds.decision(screen + fresh, target, (0, 1), dict.fromkeys(guard, True), False)
    if plan != other:
        raise ValueError("Guard changed the choice")
    answer = {
        "alarm": alarm,
        "timely": timely,
        "reference_ms": (series.expected[0] / 1e6).tolist(),
        "limits_ms": [v / 1e6 for v in target.limits],
        "decision": decision if timely else None,
        "marked": decision,
        "ignoring_checks": raw,
        "primary_supported": False,
    }
    if plan:
        if plan.design.n != len(fresh) or plan.design.k != 12:
            raise ValueError("Unexpected design")
        answer.update(ds.assessment(plan, held, guard, decision["level"]))
        answer["primary_supported"] = timely and min(decision["level"], answer["held_level"]) >= 0
    for phase, data, k in (("pilot", screen, 2), ("confirm", fresh, 12), ("assess", held, 11)):
        counts = Counts(data, target, tuple(a for a in data[0].order if a))
        arm_details = {}
        for a in sorted(data[0].order):
            arm = protocol.ASSESS[a]
            times = [p.elapsed[a] for p in data]
            observed = {
                "collection_ms": median(x[0] for x in times) / 1e6,
                "test_ms": median(x[1] for x in times) / 1e6,
                "sum_ms": median(map(sum, times)) / 1e6,
                "wall_ms": median(rows[phase, layout, i][arm]["ns"][2] for i in range(len(data)))
                / 1e6,
                "valid": sum(p.valid[a] for p in data),
            }
            if a:
                hits = [
                    sum(
                        p.valid[a]
                        and target.timely(p.elapsed[0], p.elapsed[a], total_only=(j == 0))
                        for p in data
                    )
                    for j in (0, 3)
                ]
                table = list(counts.table[a].hits)
                if hits != [table[0], table[3]]:
                    raise ValueError("Inconsistent deadline votes")
                observed.update(
                    {
                        "hits": table,
                        "passes": [j for j in range(4) if guard[a] and counts.passes(a, j, k)],
                    }
                )
            arm_details[arm] = observed
        answer[phase] = arm_details
    return answer


def study(out, lookup):
    meta, rows = trial.read(out)
    compatibility(meta, lookup)
    checks = behavior(rows)
    return {
        "launches": sum(map(len, rows.values())),
        "checks": checks,
        "layouts": {x: timing(rows, x, checks["outcomes"]) for x in trial.rt.LAYOUTS},
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/refresh"))
    cli.add_argument("--lookup", type=Path, default=Path("results/lookup"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    data = study(args.out, args.lookup)
    output = args.out / "study.json"
    if args.verify:
        if json.loads(output.read_text()) != data:
            raise ValueError("Recomputed results differ")
    else:
        with output.open("x") as dest:
            json.dump(data, dest, indent=2, allow_nan=False)
            dest.write("\n")
    print(data["launches"], data["checks"]["stable"])
    for name, d in data["layouts"].items():
        print(
            name,
            d["alarm"],
            d["marked"].get("mask"),
            d["marked"].get("level"),
            d.get("held_level"),
            d["primary_supported"],
        )


if __name__ == "__main__":
    main()
