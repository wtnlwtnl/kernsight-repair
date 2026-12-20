"""Compare real stopping times with schedule indices. Do not transfer repair outcomes."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from kernsight import immediate, neutral, serial

ROOT = Path("results")
COHORTS = ("serial-images", "shadow", "neutral-images", "serial-packages", "gems")


def sources(results, cohort):
    if cohort == "neutral-images":
        with gzip.open(results / cohort / "decisions.jsonl.gz", "rt") as f:
            for line in f:
                row = json.loads(line)
                spec = row["spec"]
                yield {
                    "index": spec["index"],
                    "group": spec["group"],
                    "load": spec["load"],
                    "m": 24 if spec["group"] == "sham" else spec["m"],
                    "signs": "".join({-1: "-", 0: ".", 1: "+"}[x] for x in row["timing"]),
                    "times": {
                        "revised": row["procedures"]["revised"]["signal"],
                        "immediate": row["immediate"],
                    },
                }
    else:
        data = json.loads((results / "neutral" / (cohort + ".json")).read_text())
        if data["cohort"] != cohort:
            raise ValueError("Unexpected monitored panel")
        yield from data["records"]


def stop(rule, signs):
    watch = rule()
    for s in signs:
        if watch.add({"+": 1, ".": 0, "-": -1}[s]):
            return watch.alarm
    return None


def status(t, m, n):
    if t:
        return "early" if t <= m else "timely"
    return "silent" if n == 24 else "censored"


def comparison(row):
    if row.get("unavailable"):
        return {"missing": True}
    sequence = row["signs"]
    m = row["m"]
    if len(sequence) > 24 or not 0 <= m <= 24:
        raise ValueError("Changed horizon")
    old = stop(neutral.Watch, sequence)
    new = stop(immediate.Watch, sequence)
    a, b = (s.position if s else None for s in (old, new))
    if a != row["times"]["revised"] or b != row["times"]["immediate"] or (a or 25) < (b or 25):
        raise ValueError("Recorded crossing changed")
    out = {"before": a, "after": b, "n": len(sequence), "m": m}
    if not new:
        return out
    out["schedule"] = new.schedule
    out["distance"] = new.distance
    out["ranking"] = list(new.evidence)
    if old:
        if new.schedule > old.position or old.position - new.position > 2:
            raise ValueError("Missed an earlier schedule")
        out["same_evidence"] = old.evidence == new.evidence
        if old.position == new.position and not out["same_evidence"]:
            raise ValueError("Changed assignment without a change in onset")
    return out


def summarize(rows, observed=False):
    events = Counter()
    changes = Counter()
    prices = Counter()
    calls = Counter()
    for x in rows:
        if x.get("missing"):
            changes["missing"] += 1
            continue
        t, u = x["before"], x["after"]
        n = x["n"]
        old, new = (status(stop_time, x["m"], 24 if observed else n) for stop_time in (t, u))
        events[f"{old}/{new}"] += 1
        if "censored" not in (old, new):
            calls["before"] += 16 + 2 * (t or n)
            calls["after"] += 16 + 2 * (u or n)
            if u != t:
                changes["advance" if t else "new"] += 1
                if t:
                    changes["earlier_by_" + str(t - u)] += 1
                    changes["different_inputs"] += int(not x["same_evidence"])
        if not u:
            continue
        shifted = x["schedule"] != u
        prices["next_band" if shifted else "same_band"] += 1
        prices["shifted_timely"] += int(shifted and new == "timely")
        if u in (14, 22) and x["distance"] == 1:
            prices["one_short"] += 1
        if t and new == old == "timely":
            p, q = serial.price(t), serial.price(x["schedule"])
            prices["less_demanding" if q > p else "equal_to_deferred"] += 1
    return {
        "cases": len(rows),
        "events": dict(events),
        "paired": dict(changes),
        "charges": dict(prices),
        "calls_on_comparable": dict(calls),
    }


def study(results, cohort):
    grouped = {}
    seen = set()
    rows = []
    for row in sources(results, cohort):
        key = row["group"]
        if "load" in row:
            key = row["load"] + "/" + key
        idx = [row.get("load"), row["index"]]
        x = comparison(row)
        rows.append({"id": idx, "group": key, **x})
        seen.add(tuple(idx))
        grouped.setdefault(key, []).append(x)
        if cohort == "shadow" and key in ("single", "double"):
            grouped.setdefault("mixed", []).append(x)
        if cohort in ("serial-packages", "gems") and key != "sham":
            grouped.setdefault("nonsham", []).append(x)
    if (
        len(seen) != len(rows)
        or len(rows) != dict(zip(COHORTS, (180, 448, 360, 25, 192), strict=True))[cohort]
    ):
        raise ValueError("Missing or duplicate setting")
    data = {"records": rows, "groups": {k: summarize(v) for k, v in grouped.items()}}
    if cohort == "shadow":
        data["at_recorded_end"] = {k: summarize(v, True) for k, v in grouped.items()}
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT / "immediate")
    cli.add_argument("--results", type=Path, default=ROOT)
    cli.add_argument("--cohort", choices=COHORTS, required=True)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    data = study(args.results, args.cohort)
    path = args.out / (args.cohort + ".json")
    if args.verify:
        if json.loads(path.read_bytes()) != data:
            raise ValueError("Different stopping comparison")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        with path.open("x") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
    for name, d in data.get("at_recorded_end", data["groups"]).items():
        print(name, d["events"], d["paired"], d["charges"], d["calls_on_comparable"])
