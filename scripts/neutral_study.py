"""Compare alarms on measured paired prefixes. Never reuse a pilot at a changed time."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

from kernsight import neutral, serial, shadow

METHODS = ("binary", "immediate", "revised")


def alarm(signs):
    watch = neutral.Watch()
    binary = serial.Watch()
    reduced = []
    immediate = None
    for t, y in enumerate(signs, 1):
        if binary.alarm is None:
            binary.add(y == 1)
        if watch.alarm is None:
            watch.add(y)
        if y:
            reduced.append(y)
            if immediate is None and (
                reduced[-8:] == [1] * 8 or (len(reduced) >= 11 and reduced[-11:].count(1) >= 10)
            ):
                immediate = t
    revised = watch.alarm.position if watch.alarm else None
    if not (immediate or 25) <= (revised or 25) <= (binary.alarm or 25):
        raise ValueError("Unexpected crossing order")
    if watch.first != immediate or (revised and watch.alarm.binary != (revised == binary.alarm)):
        raise ValueError("Different precedence or crossing")
    return {"binary": binary.alarm, "immediate": immediate, "revised": revised}


def compare(index, group, m, ref, pairs, *, expected="check", sham=False):
    signs = []
    if len(pairs) > serial.HORIZON or not 0 <= m <= serial.HORIZON:
        raise ValueError("Expected a fixed prefix length and at most 24 requests")
    for x, y in pairs:
        v = neutral.sign(ref, x, y)
        if (v == 1) != ref.vote(x, y) or (v == -1) != ref.vote(y, x):
            raise ValueError("Diverging vote")
        signs.append(v)
    times = alarm(signs)
    if expected != "check" and times["binary"] != expected:
        raise ValueError("Different recorded alarm")
    return {
        "index": index,
        "group": group,
        "m": 24 if sham else m,
        "signs": "".join({1: "+", 0: ".", -1: "-"}[y] for y in signs),
        "times": times,
    }


def records(cohort, results):
    source = results / cohort
    if cohort == "serial-images":
        import serial_images as images

        for item, _ in images.stream(source):
            s = item.spec
            yield compare(
                s["index"],
                s["group"],
                s["m"],
                item.ref,
                item.monitor,
                sham=s["group"] == "sham",
                expected=item.signals["serial"],
            )
    elif cohort == "shadow":
        import shadow_trial as experiments

        for spec, (base, pairs, _, _) in experiments.stream(source):
            if not all(ok for _, _, ok in pairs):
                raise ValueError("Invalid comparison on the GSO panel")
            yield compare(
                spec["index"],
                spec["kind"],
                spec["change"] - 16,
                shadow.Reference.from_times(base),
                [(x, y) for x, y, _ in pairs],
                sham=spec["kind"] == "sham",
            )
    elif cohort == "serial-packages":
        import serial_packages as packages

        data = packages.panel(results)[2]["projects"]
        for trial in packages.stream(source, results):
            # As in serial_packages_study, a failed behavior check invalidates
            # the whole monitoring panel. It cannot count as a minus or tie.
            if any(f[1] in ("warm", "monitor") for f in trial.failures):
                yield {
                    "index": trial.name,
                    "group": data[trial.name]["group"],
                    "m": trial.change,
                    "unavailable": True,
                    "failure": "invalid_monitoring_panel",
                }
                continue
            yield compare(
                trial.name,
                data[trial.name]["group"],
                trial.change,
                shadow.Reference.from_times(trial.warm),
                [(x, y) for _, x, y in trial.monitor],
            )
    elif cohort == "gems":
        import gem_trial as gems

        for i, (item, sham, m), case, _ in gems.stream(source, results / "language"):
            group = "sham" if sham else item["group"]
            if case is None or len(case.warm) != 16:
                yield {"index": i, "group": group, "m": m, "unavailable": True}
                continue
            row = compare(i, group, m, case.reference, case.monitor, expected=case.alarm, sham=sham)
            row["name"] = item["name"]
            if case.failure:
                row["failure"] = case.failure
            yield row
    else:
        raise ValueError("Unknown cohort")


def classify(row, method, observed=False):
    if row.get("unavailable"):
        return "missing"
    t = row["times"][method]
    if t:
        return "timely" if t > row["m"] else "early"
    return "silent" if observed or len(row["signs"]) == 24 else "censored"


def summarize(rows, *, observed=False):
    result = {"cases": len(rows), "methods": {}, "paired": {}}
    for name in METHODS:
        statuses = [classify(r, name, observed) for r in rows]
        count = Counter(statuses)
        delay = []
        charged = 0
        for s, r in zip(statuses, rows, strict=True):
            if s in ("missing", "censored"):
                continue
            t = r["times"][name]
            charged += 16 + 2 * (t or len(r["signs"]))
            if s == "timely":
                delay.append(t - r["m"])
        result["methods"][name] = {
            **{k: count[k] for k in ("early", "timely", "silent", "missing", "censored")},
            "lag": median(delay) if delay else None,
            "calls": charged,
        }
        if name == "binary":
            continue
        paired = Counter()
        changes = []
        for r in rows:
            b, z = [classify(r, k, observed) for k in ("binary", name)]
            if {b, z} & {"missing", "censored"}:
                paired["undetermined"] += 1
                continue
            paired[f"{b}/{z}"] += 1
            before, after = r["times"]["binary"], r["times"][name]
            if before != after:
                changes.append(r["index"])
            elif z == "timely":
                paired["same_timely"] += 1
        result["paired"][name] = {"counts": dict(paired), "changed": changes}
    return result


def study(cohort, results):
    rows = list(records(cohort, results))
    total = {"serial-images": 180, "shadow": 448, "serial-packages": 25, "gems": 192}[cohort]
    if len({r["index"] for r in rows}) != total or len(rows) != total:
        raise ValueError("Unexpected release census")
    groups = {
        g: summarize([r for r in rows if r["group"] == g])
        for g in sorted({r["group"] for r in rows})
    }
    if cohort == "shadow":
        groups["mixed"] = summarize([r for r in rows if r["group"] in ("single", "double")])
    if cohort in ("serial-packages", "gems"):
        groups["nonsham"] = summarize([r for r in rows if r["group"] != "sham"])
    report = {"cohort": cohort, "groups": groups, "records": rows}
    if cohort == "shadow":
        # GSO recorded exactly m+12 requests, sometimes fewer than 24.
        for row in rows:
            if not 16 <= len(row["signs"]) <= 24 or (
                row["group"] != "sham" and len(row["signs"]) != row["m"] + 12
            ):
                raise ValueError("Changed monitoring duration")
        report["through_recorded_horizon"] = {
            g: summarize(
                [
                    r
                    for r in rows
                    if r["group"] == g or (g == "mixed" and r["group"] in ("single", "double"))
                ],
                observed=True,
            )
            for g in groups
        }
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("results/neutral"))
    cli.add_argument("--cohort", required=True)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    doc = study(args.cohort, args.results)
    dest = args.out / (args.cohort + ".json")
    if args.verify:
        if json.loads(dest.read_text()) != doc:
            raise ValueError("Changed alarm comparison")
    else:
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_text(json.dumps(doc, indent=2) + "\n")
    for group, v in doc["groups"].items():
        print(
            group,
            v["cases"],
            [(d["early"], d["timely"], d["lag"], d["calls"]) for d in v["methods"].values()],
            v["paired"]["revised"]["counts"],
        )
