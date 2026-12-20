"""Replay the public package transfer from full test signatures and timing blocks."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median

import deadline_study as ds
import fedora_trial as trial

from kernsight import minimal, monitor, pilot
from kernsight.policy_controls import Counts

ARMS = trial.rt.ASSESS
NEEDED = {"pilot": 2, "confirm": 12, "assess": 11}


def selection():
    found = trial.selection.report(trial.selection.BASE)
    frame = {}
    for index, pair in enumerate(found["pairs"]):
        for group, record in pair.items():
            name = record["package"].removeprefix("python-")
            if name in frame:
                raise ValueError("Package included twice")
            frame[name] = {"pair": index, "group": group, "reported": record}
    if set(frame) != set(trial.order()):
        raise ValueError("Sample changed")
    return frame


def eligibility(record):
    info = {}
    for role, r in record["records"].items():
        if "failure" in r:
            info[role] = {"failure": r["failure"]}
        else:
            info[role] = {k: r[k] for k in ("exit", "n", "unique", "steps", "collection")}
    return {"status": record["status"], "qualification": info}


def block(i, group):
    """Never insert a substitute duration. An incorrect control invalidates the block."""
    if not group["installed"][0] or any(not trial.duration(r) for _, r in group.values()):
        return None
    order = tuple(ARMS.index(a) for a in group)
    return pilot.Block(
        i,
        order,
        {a: tuple(group[ARMS[a]][1]["ns"][:2]) for a in order},
        {a: group[ARMS[a]][0] for a in order},
    )


def summarize(groups):
    if not groups:
        return {}
    result = {}
    for name in ARMS:
        if name not in groups[0]:
            continue
        launches = [g[name] for g in groups]
        measured = [r for _, r in launches if trial.duration(r)]
        valid = sum(ok for ok, _ in launches)
        detail = {
            "launches": len(launches),
            "valid": valid,
            "measured": len(measured),
            "errors": dict(Counter(r.get("failure", "changed") for ok, r in launches if not ok)),
        }
        if measured:
            for key, values in {
                "collection": [r["ns"][0] for r in measured],
                "test": [r["ns"][1] for r in measured],
                "sum": [sum(r["ns"][:2]) for r in measured],
                "pytest": [r["ns"][2] for r in measured],
                "elapsed": [r["elapsed"] for r in measured],
            }.items():
                detail[key + "_ms"] = median(values) / 1e6
        result[name] = detail
    return result


def scores(data, target, guards, k):
    counts = Counts(data, target, tuple(a for a in data[0].order if a))
    result = {}
    for a, evidence in sorted(counts.table.items()):
        hits = [
            sum(
                r.valid[a] and target.timely(r.elapsed[0], r.elapsed[a], total_only=total)
                for r in data
            )
            for total in (True, False)
        ]
        if hits != [evidence.hits[0], evidence.hits[-1]]:
            raise ValueError("Inconsistent stage votes")
        passes = [j for j in range(4) if counts.passes(a, j, k)]
        # D is a diagnostic singleton at bit 2. It must never join the live policy.
        result[ARMS[a]] = {
            "hits": list(evidence.hits),
            "package_only": passes,
            "live": passes if guards[a] else [],
        }
    return result


def judge(item, valid):
    outcomes = item["panels"]
    guards = {a: valid[arm] for a, arm in enumerate(ARMS)}
    n = len(item["history"])
    result = {
        "alarm": item["alarm"],
        "active": item["active"],
        "interrupted": item["interrupted"],
        "monitor": n + int(item["interrupted"]),
        "launches": n
        + int(item["interrupted"])
        + sum(len(g) for groups in outcomes.values() for g in groups),
        "timing": {key: summarize(groups) for key, groups in outcomes.items() if groups},
        "confirmed": False,
        "primary_supported": False,
        "complete": False,
        "complete_supported": False,
        "reason": "interrupted"
        if item["interrupted"]
        else ("silent" if item["alarm"] is None else "early"),
    }
    if n <= trial.jobs.WARM:
        if not item["interrupted"]:
            raise ValueError("Incomplete reference observations")
        return result
    stream = monitor.Stream.from_records(item["history"])
    if stream.first("combined", "contract", 1) != item["alarm"]:
        raise ValueError("Changed trigger")
    target = minimal.Target(tuple(map(float, 1.5 * stream.expected[0])), (0, 1))
    result["reference_ms"] = (stream.expected[0] / 1e6).tolist()
    result["limits_ms"] = [v / 1e6 for v in target.limits]
    result["reference_sum_ms"] = median(map(sum, stream.times[: trial.jobs.WARM])) / 1e6
    pos, frames = 0, {}
    for key, expected in trial.BLOCKS.items():
        panel = outcomes[key]
        if not item["active"] and key != "assess":
            if panel:
                raise ValueError("Measurements should stop after a missed alarm")
            continue
        if len(panel) != expected:
            raise ValueError("Incomplete phase")
        rows = [block(pos + i, g) for i, g in enumerate(panel)]
        pos += expected
        if None in rows:
            continue
        frames[key] = rows
        result[key] = scores(rows, target, guards, NEEDED[key])

    if not item["active"]:
        return result
    if "pilot" not in frames or "confirm" not in frames:
        result["reason"] = "incomplete"
        return result
    decision, frozen = ds.decision(
        frames["pilot"] + frames["confirm"], target, (0, 1), guards, False
    )
    result["decision"] = decision
    if not frozen:
        result["reason"] = "pilot"
        return result
    if (frozen.design.n, frozen.design.k) != (16, 12):
        raise ValueError("Unexpected two-site trial")
    result["confirmed"] = decision["level"] >= 0
    result["complete"] = decision["level"] >= 1
    if "assess" not in frames:
        result["reason"] = "incomplete assessment" if result["confirmed"] else "confirmation"
        return result
    # Hide the static comparison and every unused alternative from the returned claim.
    held = [b.restrict(frozen.arms) for b in frames["assess"]]
    result.update(ds.assessment(frozen, held, guards, decision["level"]))
    level = min(decision["level"], result["held_level"])
    result["primary_supported"] = level >= 0
    result["complete_supported"] = level >= 1
    result["reason"] = (
        "supported" if level >= 0 else "assessment" if result["confirmed"] else "confirmation"
    )
    return result


def totals(items):
    """The original group size stays in the denominator, including failed qualifications."""
    eligible = [x for x in items if x["status"] == "eligible"]
    reasons = Counter(x.get("reason", x["status"]) for x in items)
    counts = {
        "selected": len(items),
        "eligible": len(eligible),
        "tests": sum(x["qualification"]["installed"]["n"] for x in eligible),
        "passed": sum(x["qualification"]["installed"]["steps"]["call/passed"] for x in eligible),
        "trials": sum(x["launches"] for x in eligible),
        "reasons": dict(reasons),
        "nominees": sum("mask" in x.get("decision", {}) for x in eligible),
        "procedural_cost": sum(x.get("decision", {}).get("cost", 0) for x in eligible),
        **{
            k: sum(x[k] for x in eligible)
            for k in ("active", "confirmed", "primary_supported", "complete", "complete_supported")
        },
    }
    held = [x["assess"] for x in eligible if "assess" in x]
    counts["held_evaluable"] = len(held)
    counts["package_only"] = {
        arm: [sum(j in h[arm]["package_only"] for h in held) for j in range(4)] for arm in ARMS[1:]
    }
    counts["live_available"] = [
        sum(any(j in row["live"] for row in h.values()) for h in held) for j in range(4)
    ]
    counts["invalid_launches"] = sum(
        stat["launches"] - stat["valid"]
        for x in eligible
        for data in x["timing"].values()
        for stat in data.values()
    ) + sum(x["interrupted"] for x in eligible)
    return counts


def integrity(out, cases):
    """A matching ordered digest also determines each unordered digest and tally."""
    expected = {x["name"]: x["records"]["installed"] for x in cases if x["status"] == "eligible"}
    n = 0
    ns = 0

    def compare(reference, r):
        if "failure" not in r and trial.rt.signature(r) == trial.rt.signature(reference):
            keys = ("inventory", "unordered", "steps", "collection")
            if any(r[k] != reference[k] for k in keys):
                raise ValueError("Inconsistent inventory or outcome counts")

    for x in cases:
        if x["name"] in expected:
            compare(expected[x["name"]], x["records"]["previous"])
    with gzip.open(out / trial.ARCHIVE, "rt") as handle:
        for line in handle:
            item = json.loads(line)
            compare(expected[item["spec"][0]], item["result"])
            n += 1
            ns += item["result"]["elapsed"]
    return {"launches": n, "recorded_ns": ns}


def study(out, live, refresh):
    meta, cases, values = trial.recover(out)
    table = selection()
    guards = trial.checks(meta, live, refresh)
    if guards["D"] or not guards["installed"]:
        raise ValueError("Expected ineligible static action and a valid control")
    for case in cases:
        table[case["name"]].update(eligibility(case))
    for value in values:
        table[value["name"]].update(judge(value, guards))
    ledger = integrity(out, cases)
    if ledger["launches"] != sum(x.get("launches", 0) for x in table.values()):
        raise ValueError("Missing or duplicated launches")
    return {
        "ledger": ledger,
        "checks": guards,
        "projects": table,
        "groups": {
            key: totals([v for v in table.values() if v["group"] == key])
            for key in ("high", "near")
        },
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/fedora"))
    cli.add_argument("--live", type=Path, default=Path("results/live"))
    cli.add_argument("--refresh", type=Path, default=Path("results/refresh"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    result = study(args.out, args.live, args.refresh)
    path = args.out / "study.json"
    if args.verify:
        if json.loads(path.read_text()) != result:
            raise ValueError("Changed package transfer analysis")
    else:
        with path.open("x") as handle:
            json.dump(result, handle, indent=2, allow_nan=False)
            handle.write("\n")
    for group, stats in result["groups"].items():
        print(group, stats)


if __name__ == "__main__":
    main()
