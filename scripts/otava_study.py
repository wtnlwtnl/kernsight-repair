"""Compare published and internal detectors with identical downstream measurements."""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import catalog_study
import grade_study
import numpy as np
import otava_trial as exp
import path_study
import range_study
from compare_sets import PRIMARY

from kernsight import bayes, pilot, ranges
from kernsight.jobs import WARM
from kernsight.minimal import Target


def posterior(values):
    """Recompute the whole prefix so that scaling never depends on a future latency."""
    for end in range(WARM + 1, len(values) + 1):
        x = values[:end]
        delta = x - x.min(axis=0)
        width = delta.max(axis=0)
        data = np.divide(delta, width, out=np.zeros_like(delta), where=width != 0)
        trace = bayes.bayesian(data, states=end + 1)
        if trace.discarded.any():
            raise ValueError("Unexpected approximation")
        if abs(trace.mode[-1] - trace.mode[-2]) > 1:
            return end - 1
    return None


def historical(st, at, rows, held, local):
    rank = st.rank(at)
    goal = Target(tuple((1.5 * st.expected[at]).tolist()), rank[:2], local=local)
    proposal = pilot.nominate(rows[:3], goal, rank, rule="separate")
    if not proposal.mask:
        return 0, 0, proposal.executions, -1, -1
    n = ranges.Trial(proposal, 26).design.n
    sample = grade_study.schedule(n, rows[:10], rows[10:20], rows[20:])
    result = range_study.compare(proposal, sample, 26)
    level = result["scope"]
    if level < 0:
        return proposal.mask, 0, result["cost"], -1, -1
    supported = ranges.dense(ranges.Geometry.from_target(goal), proposal.mask, held, 11)
    return proposal.mask, proposal.mask, result["cost"], level, supported


def compare(source, s, st, extra, at):
    is_sql = source == "paths"
    if is_sql:
        _, cut, guard, (chart, _, rows, held, _) = extra
        ref = path_study.classify(
            held, Target(chart.limits, tuple(s["edit"][:2]), local=False), guard
        )
        group = (
            ("sham_hot" if s["hot"] else "sham")
            if s["sham"]
            else ("hot" if s["hot"] else "standard")
        )
        at["aligned"] = chart.first()
    else:
        cut, rows, held = extra
        group = "standard" if s["kind"] in PRIMARY else s["kind"]
    at.update(
        time=st.first("combined", "contract", 1.0),
        cusum=st.first("combined", "cusum", cut),
        bayes=posterior(st.times / st.expected),
    )
    cache = {}
    for key, position in at.items():
        timely = position is not None and position >= s["change"]
        for local in [False] if is_sql else [True, False]:
            proposed, mask, cost, level, support = 0, 0, 0, -1, -1
            if timely:
                pair = (position, local)
                if pair not in cache:
                    if is_sql:
                        plan = chart.propose(position, s["edit"])
                        result = catalog_study.replay(
                            rows, plan.orders["plan"][:3], plan.target, guard
                        )
                        m = result.retained
                        cache[pair] = (
                            result.nominee,
                            m,
                            result.cost,
                            result.level,
                            ref[m].supported if m else -1,
                        )
                    else:
                        cache[pair] = historical(st, position, rows, held, local)
                proposed, mask, cost, level, support = cache[pair]
            if cost > 80 or (support >= 0 and not mask):
                raise ValueError("Wrong timing or assessment budget")
            yield {
                "source": source,
                "index": s["index"],
                "group": group,
                "goal": "local" if local else "job",
                "rule": key,
                "switch": s["change"],
                "alarm": position,
                "early": position is not None and position < s["change"],
                "absent": position is None,
                "timely": timely,
                "lag": position - s["change"] if timely else None,
                "proposed": bool(proposed),
                "mask": mask,
                "retained": bool(mask),
                "cost": cost,
                "level": level,
                "supported": support >= 0,
                "range_ok": bool(mask and support >= level),
                "five": bool(mask and level >= 501 and support >= 501),
            }


def summary(rows):
    lag = [r["lag"] for r in rows if r["timely"]]
    return {
        "total": len(rows),
        "lag_median": statistics.median(lag) if lag else None,
        **{
            key: sum(r[key] for r in rows)
            for key in (
                "early",
                "absent",
                "timely",
                "proposed",
                "retained",
                "cost",
                "supported",
                "range_ok",
                "five",
            )
        },
    }


def collect(buckets, base):
    totals = {}
    for rule, rows in buckets.items():
        counts = Counter()
        for a, b in zip(buckets[base], rows, strict=True):
            if a["index"] != b["index"]:
                raise ValueError("Unpaired releases")
            counts[(a["supported"], b["supported"])] += 1
        totals[rule] = {
            **summary(rows),
            "base_only": counts[True, False],
            "other_only": counts[False, True],
            "both": counts[True, True],
            "neither": counts[False, False],
        }
    return totals


def analyze(root, out, source, file=None):
    data = defaultdict(lambda: defaultdict(list))
    ns = []
    calls = 0
    writer = None
    for s, st, extra, row, at in exp.stream(root, out, source):
        calls += len(st.chart("combined", "contract")) * (st.times.shape[1] + 1)
        ns.append(row["ns"])
        for d in compare(source, s, st, extra, at):
            data[d["group"] + "/" + d["goal"]][d["rule"]].append(d)
            if file is not None:
                if not writer:
                    writer = csv.DictWriter(file, fieldnames=list(d))
                    writer.writeheader()
                writer.writerow(d)
    base = "aligned" if source == "paths" else "time"
    return {
        "source": source,
        "cases": len(ns),
        "detector_calls": calls,
        "total_ns": sum(ns),
        "median_ns": statistics.median(ns),
        "baseline": base,
        "groups": {k: collect(v, base) for k, v in sorted(data.items())},
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/otava"))
    cli.add_argument("--source", choices=exp.COUNTS, required=True)
    cli.add_argument("--decisions", type=Path)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if args.decisions:
        with args.decisions.open("x", newline="") as f:
            doc = analyze(args.root, args.out, args.source, f)
    else:
        doc = analyze(args.root, args.out, args.source)
    summary_file = args.out / (args.source + ".json")
    if args.verify:
        if json.loads(summary_file.read_text()) != doc:
            raise ValueError("Downstream comparison changed")
    else:
        with summary_file.open("x") as f:
            json.dump(doc, f, indent=2, allow_nan=False)
            f.write("\n")
    for k, v in doc["groups"].items():
        print(k, {rule: r["supported"] for rule, r in v.items()})


if __name__ == "__main__":
    main()
