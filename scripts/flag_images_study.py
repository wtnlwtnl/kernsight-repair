"""Recount all flag-alarm decisions, including lost opportunities at tougher cutoffs."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

import flag_images as trial
import neutral_images_study as filtered
import neutral_study
import order_range_study as audit
import serial_images_study as check

from kernsight import neutral, order_range


def first(values, d, both):
    for t in range(d, len(values) + 1):
        if all(values[t - d : t]):
            return t
        if both and t >= d + 3 and sum(values[t - d - 3 : t]) >= d + 2:
            return t
    return None


def recheck(item, permutation):
    """Price by the first crossing. Do not apply the band floor to its timeliness."""
    times = item.monitor
    flags = [
        int(
            8 * sum(row) > 5 * sum(item.ref.twice)
            or any(4 * x > 3 * y for x, y in zip(row, item.ref.twice, strict=True))
        )
        for row in times
    ]
    if flags != [int(item.ref.pressure(x) > 1) for x in times]:
        raise ValueError("Changed an individual alarm")
    stamps, votes = {}, {}
    for prefix, order in (
        ("", permutation + list(range(len(permutation), 48))),
        ("clock_", list(range(48))),
    ):
        bits = [flags[j] for j in order]
        count = sum(bits[:24])
        votes[prefix + "reference"] = count
        votes[prefix + "live"] = bits[24:]
        for label in trial.FLOORS:
            d = trial.calendar(label).delays[count]
            stamps[prefix + label] = first(bits[24:], d, True)
        if not prefix:
            signs = [
                neutral.sign(item.ref, times[i], times[j])
                for i, j in zip(order[24:], order[:24], strict=True)
            ]
            stamps.update(
                unpriced=stamps["band19"],
                simple=first(bits[24:], 2, False),
                binary=filtered.alerts(signs),
                filtered=neutral_study.alarm(signs)["revised"],
            )
            votes["signs"] = signs
    if stamps != item.signals:
        raise ValueError("Changed a first crossing")
    return votes


def decision(item, name, measured):
    t = item.signals[name]
    eligible = name in item.rankings
    if eligible != (t is not None and t > item.spec["m"]):
        raise ValueError("Changed timing of nomination")
    b = trial.band(name, t) if eligible else t
    effective = replace(item, signals={**item.signals, name: b})
    result = check.decision(effective, name, measured)
    result.update(
        signal=t,
        band=b if eligible else None,
        lag=t - item.spec["m"] if eligible else None,
        monitor=16 + (0 if name == "simple" else 24) + (t or 24),
        wasted_pilot=21 * int(result["early"]),
    )
    if "mask" not in result:
        return result
    plan = item.plans[name]
    action = item.actions[result["mask"]]
    claim = order_range.confirm(plan, b, action.rows, action.guards, action.choices)
    table, points = audit.scores(plan, action.rows, action.guards)
    if (
        tuple(points) != claim.scores
        or table["k0"] != claim.nominal.minimum
        or table["valid"] != claim.nominal.valid
        or bool(claim.nominal.level) != result["issued"]
    ):
        raise ValueError("Different joint support or veto")
    result.update(radius=claim.radius_bp, clauses=claim.nominal.design.columns)
    return result


def summary(item, doc):
    counts = Counter()
    for phase, obs in doc["entries"]:
        counts[phase] += len(obs[1])
    votes = recheck(item, doc["permutation"])
    arm_count = sum(len(a.guards) for a in item.actions.values())
    if (
        counts["prior"] != 52
        or counts["current"] != 12
        or counts["warm"] != 3
        or counts["pilot"] != 21 * int(bool(item.rankings))
        or counts["confirm"] != 52 * len(item.actions)
        or counts["edge"] != 4 * arm_count
        or counts["bsds"] != 400 * arm_count
        or counts["large"] != 200 * arm_count
        or len(doc["bits"]) != sum(len(a.rows) for a in item.actions.values())
    ):
        raise ValueError("Lost requests or order draws")
    table = check.tabulate(item)
    procs = {key: decision(item, key, table) for key in trial.RULES}
    priced, unpriced = procs["band19"], procs["unpriced"]
    if (
        any(
            priced.get(k) != unpriced.get(k)
            for k in ("signal", "order", "mask", "policy", "assessment", "n")
        )
        or priced["issued"]
        and not unpriced["issued"]
    ):
        raise ValueError("Price control switched intervention or relaxed the test")
    return {
        "spec": item.spec,
        "votes": votes,
        "calls": dict(counts),
        "actions": sorted(item.actions),
        "choices": len(doc["bits"]),
        "procedures": procs,
    }


def compare(rows, left, right):
    counts = Counter()
    for row in rows:
        a, b = (row["procedures"][name] for name in (left, right))
        for k in ("timely", "issued", "opposite"):
            if a[k] != b[k]:
                counts[k + ("_gain" if a[k] else "_loss")] += 1
        aok, bok = (check.supported(z, "bsds") for z in (a, b))
        if aok != bok:
            lost = b if aok else a
            reason = (
                "early"
                if lost["early"]
                else "silence"
                if not lost["timely"]
                else (
                    "pilot"
                    if "mask" not in lost
                    else "confirmation"
                    if not lost["issued"]
                    else "assessment"
                )
            )
            counts[("gain_" if aok else "loss_") + reason] += 1
    return {"panels": check.gains(rows, left, right), "stages": dict(counts)}


def group(rows):
    total = Counter()
    for row in rows:
        total.update(row["calls"])
    methods = {}
    for name in trial.RULES:
        result = check.outcomes(rows, name)
        actions = [row["procedures"][name] for row in rows]
        result["wasted_pilot"] = sum(a["wasted_pilot"] for a in actions)
        result["radius"] = sum(a.get("radius", 0) > 0 for a in actions)
        result["five"] = sum(a.get("radius", 0) >= 500 for a in actions)
        result["monitor_and_trial"] = result["monitor"] + result["cost"]
        methods[name] = result
    result = {
        "n": len(rows),
        "procedures": methods,
        "calls": dict(total),
        "bits": sum(r["choices"] for r in rows),
        "band19_minus": {
            name: compare(rows, "band19", name) for name in trial.RULES if name != "band19"
        },
        "chronology": {name: compare(rows, "clock_" + name, name) for name in trial.FLOORS},
        "reference": dict(Counter(str(row["votes"]["reference"]) for row in rows)),
        "clock_reference": dict(Counter(str(row["votes"]["clock_reference"]) for row in rows)),
    }
    if rows[0]["spec"]["group"] == "mixed":
        triples = {}
        for ops in sorted({tuple(r["spec"]["ops"]) for r in rows}):
            cases = [r for r in rows if tuple(r["spec"]["ops"]) == ops]
            triples["-".join(map(str, ops))] = {
                "cases": len(cases),
                "support": {
                    name: sum(check.supported(r["procedures"][name], "bsds") for r in cases)
                    for name in trial.RULES
                },
            }
        result["by_triple"] = triples
    return result


def run(out, verify):
    path = out / check.AUDIT
    records = (summary(item, doc) for item, doc in trial.stream(out))
    if verify:
        with gzip.open(path, "rt") as f:
            for record, line in zip(records, f, strict=True):
                if record != json.loads(line):
                    raise ValueError("Different archived decision")
    else:
        trial.src.original.save(path, records)
    with gzip.open(path, "rt") as f:
        all_rows = list(map(json.loads, f))

    if len(all_rows) != 180 or len({r["spec"]["index"] for r in all_rows}) != 180:
        raise ValueError("Changed native schedule")
    stats = {
        g: group([r for r in all_rows if r["spec"]["group"] == g])
        for g in trial.src.original.GROUPS
    }
    triples = stats["mixed"]["by_triple"]
    if len(triples) != 20 or any(x["cases"] != 6 for x in triples.values()):
        raise ValueError("Incomplete census")
    for key, result in stats["mixed"]["procedures"].items():
        print(
            key,
            result["early"],
            result["timely"],
            result["nominated"],
            result["issued"],
            result["tests"]["bsds"]["both"],
            result["two_sizes"],
        )
    dest = out / "study.json"
    if verify:
        if json.loads(dest.read_text()) != stats:
            raise ValueError("Different group totals")
    else:
        with dest.open("x") as f:
            json.dump(stats, f, indent=2, allow_nan=False)
            f.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=trial.ROOT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    run(args.out, args.verify)
