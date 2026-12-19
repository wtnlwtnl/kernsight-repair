"""Downstream effect of detector and ranker choices on the same mixed jobs."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd
from calibrate_jobs import LEVELS, rebuild
from compare_sets import CONTROL, PRIMARY, Full, restrict
from mixed_releases import KEYS, inspect_record, schedule

from kernsight import assessment as sc
from kernsight import minimal as mi
from kernsight.jobs import detect
from kernsight.monitor import CHANNELS, CHARTS, RANKERS, Stream


def methods(stream, cutoffs):
    for group in CHANNELS:
        for p in LEVELS:
            for key in CHARTS:
                t = stream.first(group, key, cutoffs[str(p)][group][key])
                yield (group, key, str(p), "projection", t)
        t = stream.first(group, "contract", 1.0)
        for method in RANKERS if group == "combined" else ["projection"]:
            yield (group, "contract", "fixed", method, t)


def evaluate(record, spec, cutoffs):
    trace, (first, _, audit, held) = inspect_record(record, spec)
    stream = Stream.from_records(trace)
    limits = tuple((1.5 * stream.expected[-1]).tolist())
    for group in CHANNELS:
        alarm = detect(trace, monitor_components=group == "combined")
        t = stream.first(group, "contract", 1.0)
        if (alarm.index if alarm else None) != t:
            raise ValueError("Detector decision changed")
        if alarm and not all(stream.rank(t, k) == order for k, order in alarm.order.items()):
            raise ValueError("Original ranker changed")
    cache = {}
    episodes = []
    for channels, method, level, ranking, t in methods(stream, cutoffs):
        eligible = t is not None and t >= spec["change"]
        a = b = chosen = kept = cost = 0
        if eligible:
            # Counts are constant after the switch. Every eligible alert has
            # the exact same target and therefore the same replay inputs.
            if not np.array_equal(1.5 * stream.expected[t], limits):
                raise ValueError("Unmatched arm counts at alarm")
            i, j = stream.rank(t, ranking)[:2]
            a, b = 1 << i, 1 << j
            if (i, j) not in cache:
                mapping = (0, a, b, a | b)
                policy = sc.decide(
                    restrict(first, mapping),
                    restrict(audit, mapping),
                    mi.Target(tuple((1.5 * stream.expected[t]).tolist()), (i, j)),
                )
                m, n, c = policy["joint"]
                cache[i, j] = (mapping[m], mapping[n], c)
            chosen, kept, cost = cache[i, j]
        episodes.append((channels, method, level, ranking, t, a, b, chosen, kept, cost))
    stats = sc.evaluate(
        [Full(r.seed, r.order, r.elapsed, r.outputs) for r in held], mi.Target(limits, (0, 1))
    )
    possible = any(stats[i].feasible for i in range(1, 7))
    truth = spec["expected"]
    for channels, method, level, ranking, t, a, b, chosen, kept, cost in episodes:
        timely = bool(a)
        hit = bool(truth and (a | b) & truth == truth)
        yield {
            "index": spec["index"],
            "kind": spec["kind"],
            "channels": channels,
            "level": level,
            "method": method,
            "ranking": ranking,
            "early": t is not None and not timely,
            "timely": timely,
            "delay": t - spec["change"] if timely else -1,
            "rank1": bool(truth & a),
            "cover": hit,
            "single_hit": bool(truth & a and truth.bit_count() == 1),
            "opportunity": possible,
            "within": any(stats[s].feasible for s in (a, b, a | b)),
            "exact": bool(kept and truth == kept),
            "extra": bool(kept & ~truth),
            **sc.score(stats, chosen, kept, cost),
        }


def summarize(piece):
    r = sc.summary(piece.drop(columns=["channels", "level", "method", "ranking", "delay"]))
    delay = piece.loc[piece.timely, "delay"]
    r["median_delay"] = float(delay.median()) if len(delay) else None
    return r


def study(mixed, folder):
    calibrate = rebuild(folder)
    if calibrate != json.loads((folder / "calibration.json").read_text()):
        raise ValueError("Calibration records changed")
    specs = list(schedule())
    rows = []
    with gzip.open(mixed / "mixed.jsonl.gz", "rt") as data:
        for spec, line in zip(specs, data, strict=True):
            rows.extend(evaluate(json.loads(line), spec, calibrate["cutoffs"]))
    df = pd.DataFrame(rows)
    settings = ["channels", "level", "method", "ranking"]
    if (
        df.duplicated(["index", *settings]).any()
        or df.isna().any().any()
        or not df.groupby(settings).size().eq(len(specs)).all()
    ):
        raise ValueError("Incomplete comparator grid")
    joint = json.loads((mixed / "sets.json").read_text())["primary"]

    def collect(t):
        return {"/".join(k): summarize(g) for k, g in t.groupby(settings)}

    primary = df[df.kind.isin(PRIMARY)]
    by_level = collect(primary)
    for group in CHANNELS:
        comp = by_level[f"{group}/fixed/contract/projection"]
        if any(
            v != joint[group]["joint"][k]
            for k, v in comp.items()
            if k in joint[group]["joint"] and k not in ("mean_gain", "median_gain")
        ):
            raise ValueError("Fixed monitor contradicts the independent replay")
    sensitivity = primary[primary.level.isin(["95", "fixed"])]
    without = {
        k: collect(
            sensitivity[
                sensitivity["index"].isin([s["index"] for s in specs if k not in s["keys"]])
            ]
        )
        for k in KEYS
    }
    return {
        "episodes": len(specs),
        "policies": len(by_level),
        "primary": by_level,
        "controls": collect(df[df.kind.isin(CONTROL)]),
        "by_kind": {k: collect(t) for k, t in df.groupby("kind")},
        "without": without,
    }, df


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/monitors"))
    parser.add_argument("--mixed", type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--decisions", type=Path)
    args = parser.parse_args()
    doc, table = study(args.mixed or args.out.parent / "mixed", args.out)
    dest = args.out / "monitors.json"
    if args.verify:
        if doc != json.loads(dest.read_text()):
            raise ValueError("Monitor results changed")
    else:
        with dest.open("x") as f:
            json.dump(doc, f, indent=2, allow_nan=False)
            f.write("\n")
    if args.decisions:
        table.to_csv(args.decisions, index=False, mode="x")
    print(doc["episodes"], "releases,", doc["policies"], "monitor and ranker settings")
    q = {k: v for k, v in doc["primary"].items() if "/95/" in k or "/fixed/" in k}
    print(pd.DataFrame(q).T[["early", "timely", "rank1", "cover", "within", "minimal", "exact"]])


if __name__ == "__main__":
    main()
