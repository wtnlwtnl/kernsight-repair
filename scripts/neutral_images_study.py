"""Check sensor prefixes and fully evaluate each later order for each monitored setting."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

import neutral_images as trial
import neutral_study
import serial_images_study as check

from kernsight import neutral


def alerts(symbols, excluded=()):
    kept = [j for j in range(1, 25) if j not in excluded]
    values = [symbols[j - 1] for j in kept]
    for t in range(8, len(values) + 1):
        signs = values[:t]
        if signs[-8:] == [1] * 8 or (t >= 11 and signs[-11:].count(1) >= 10):
            return kept[t - 1]
    return None


def summary(item, doc):
    costs = Counter()
    for phase, obs in doc["entries"]:
        costs[phase] += len(obs[1])
    signs = [neutral.sign(item.ref, x, y) for x, y in item.monitor]
    crossing = neutral_study.alarm(signs)
    alarms = {
        "binary": alerts(signs),
        "revised": crossing["revised"],
        "known": alerts(signs, item.spec["small"]),
        "run": next((t for t in range(8, 25) if signs[t - 8 : t] == [1] * 8), None),
    }
    immediate = crossing["immediate"]
    due = {14: 16, 15: 16, 22: 24, 23: 24}.get(immediate, immediate)
    if item.signals != alarms or (alarms["revised"] or 25) != min(
        due or 25, alarms["binary"] or 25
    ):
        raise ValueError("Different sensor output")
    if not item.spec["small"] and alerts(signs) != alarms["known"]:
        raise ValueError("Same input mark, different time")
    if (
        costs["prior"] + costs["current"] != 64
        or costs["warm"] != 3
        or costs["pilot"] != 21 * int(bool(item.rankings))
        or costs["confirm"] != 52 * len(item.actions)
    ):
        raise ValueError("Different physical charges")
    for key, n in (("edge", 4), ("bsds", 400), ("large", 200)):
        target = n * sum(len(obs.guards) for obs in item.actions.values())
        if costs[key] != target:
            raise ValueError("Missing held or boundary evaluation")
    tables = check.tabulate(item)
    outcomes = {k: check.decision(item, k, tables) for k in trial.RULES}
    if not item.spec["small"] and outcomes["binary"] != outcomes["known"]:
        raise ValueError("Full-input equivalence failed")
    if alarms["binary"] == alarms["revised"] and outcomes["binary"] != outcomes["revised"]:
        raise ValueError("Should have used the binary path")
    return {
        "spec": item.spec,
        "positions": sum(doc["bits"][:24]),
        "choices": len(doc["bits"]),
        "timing": signs,
        "immediate": immediate,
        "calls": dict(costs),
        "actions": sorted(item.actions),
        "procedures": outcomes,
    }


def contrast(rows):
    pairs = Counter()
    gains = Counter()
    deferred = Counter()
    for r in rows:
        b, a = (r["procedures"][name] for name in ("binary", "revised"))
        initial = r["immediate"]
        if initial and initial != a["signal"]:
            deferred["timely" if a["timely"] else "early"] += 1
        if a["signal"] == b["signal"]:
            z = "same"
        elif b["signal"] is None:
            z = "new_timely" if a["timely"] else "new_early"
        else:
            if a["signal"] is None or a["signal"] > b["signal"]:
                raise ValueError("Missed earlier binary signal")
            z = "advance" if a["timely"] else "timely_to_early" if b["timely"] else "earlier_early"
        pairs[z] += 1
        if check.supported(a, "bsds") != check.supported(b, "bsds"):
            gains[z + ("_gain" if check.supported(a, "bsds") else "_loss")] += 1
    return {"alarms": dict(pairs), "supported": dict(gains), "deferred": dict(deferred)}


def group(rows):
    calls = Counter()
    immediate = Counter()
    small = Counter()
    for r in rows:
        calls.update(r["calls"])
        for t in r["spec"]["small"]:
            small[str(r["timing"][t - 1])] += 1
        t = r["immediate"]
        state = (
            "silent"
            if not t
            else "early"
            if t <= r["spec"]["m"] or r["spec"]["group"] == "sham"
            else "timely"
        )
        immediate[state] += 1
    results = {
        "rows": len(rows),
        "calls": dict(calls),
        "immediate": dict(immediate),
        "small": dict(small),
        "bit_count": sum(r["choices"] for r in rows),
        "paired_live_last": sum(r["positions"] for r in rows),
        "procedures": {name: check.outcomes(rows, name) for name in trial.RULES},
        "revised_minus": {
            name: check.gains(rows, "revised", name) for name in trial.RULES if name != "revised"
        },
        "paired": contrast(rows),
    }
    if rows[0]["spec"]["group"] == "mixed":
        groups = {}
        for ops in sorted({tuple(r["spec"]["ops"]) for r in rows}):
            subset = [r for r in rows if tuple(r["spec"]["ops"]) == ops]
            groups["-".join(map(str, ops))] = {
                "cases": len(subset),
                "support": {
                    name: sum(check.supported(r["procedures"][name], "bsds") for r in subset)
                    for name in trial.RULES
                },
                "paired": contrast(subset),
            }
        results["by_triple"] = groups
    return results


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
    stats = {}
    for mode in trial.PANEL:
        rows = [r for r in all_rows if r["spec"]["load"] == mode]
        if len(rows) != 180 or len({r["spec"]["index"] for r in rows}) != 180:
            raise ValueError("Changed load schedule")
        stats[mode] = {
            g: group([r for r in rows if r["spec"]["group"] == g])
            for g in trial.src.original.GROUPS
        }
        by = stats[mode]["mixed"]["by_triple"]
        if len(by) != 20 or any(z["cases"] != 6 for z in by.values()):
            raise ValueError("Unexpected number of triple configurations")
        for name, r in stats[mode].items():
            print(
                mode,
                name,
                [
                    (
                        v["early"],
                        v["timely"],
                        v["issued"],
                        v["tests"]["bsds"]["both"],
                        v["two_sizes"],
                    )
                    for v in r["procedures"].values()
                ],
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
