"""From a first alarm to a supported decision over every local deadline choice."""

from __future__ import annotations

import argparse
import gzip
import json
import statistics
from collections import Counter
from pathlib import Path

import calibrate_jobs as stable
import grade_study
import otava_study
import otava_trial
import path_trial as sql

from kernsight import correlation, deadlines, jobs, minimal, monitor
from kernsight import policy_controls as pc

METHODS = {
    f"{method}{width}": (width, method) for width in (10, 20) for method in correlation.METHODS
}
REPORTS = ("fixed", "switch", "boundary")
SOURCES = tuple(otava_trial.COUNTS)


def controls(root, database):
    if database:
        with gzip.open(root / "paths/in-control.jsonl.gz", "rt") as f:
            _, control = sql.census()
            for s, line in zip(control, f, strict=True):
                d = json.loads(line)
                if s != d["spec"]:
                    raise ValueError("Unpaired calibration request")
                yield sql.monitor(s, sql.tickets(s), d["trace"]).stream
    else:
        with gzip.open(root / "monitors/stable.jsonl.gz", "rt") as f:
            for s, line in zip(stable.design(), f, strict=True):
                d = json.loads(line)
                if s != d["spec"]:
                    raise ValueError("Different calibration jobs")
                history = [jobs.Observation(v, s["counts"]) for v in d["trace"]]
                yield monitor.Stream.from_records(history)


def scores(st, width, method):
    chart = correlation.Online(width, method, warm=jobs.WARM)
    candidates = []
    for i, x in enumerate(st.times / st.expected):
        value = chart.add(x)
        if value is not None:
            candidates.append((i, value))
    if not candidates:
        raise ValueError("No post-reference window")
    return candidates, len(chart.points), chart.constants


def calibrate(root, database):
    samples = {k: [] for k in METHODS}
    for st in controls(root, database):
        if len(st.times) != 40:
            raise ValueError("Changed reference horizon")
        for key, args in METHODS.items():
            trace, _, _ = scores(st, *args)
            samples[key].append(max(v for _, v in trace))
    if any(len(v) != (256 if database else 224) for v in samples.values()):
        raise ValueError("Wrong calibration sample")
    cutoffs = {k: correlation.cutoff(v) for k, v in samples.items()}
    audit = {
        k: {"n": len(v), "above": sum(s > cutoffs[k] for s in v), "cut": round(cutoffs[k], 6)}
        for k, v in samples.items()
    }
    return cutoffs, audit


def verdicts(plan, sample, assignments, target, guards, k):
    counts = pc.Counts(sample, target, plan.arms[1:])
    compact = deadlines.Panel(plan, sample, guards)
    anchor = compact.anchor(k)
    if anchor != (guards[plan.rule.default] and counts.passes(plan.rule.default, plan.rule.all, k)):
        raise ValueError("Anchor witness mismatch")
    answers = {key: counts.confirms(assignments[key], k, guards) for key in REPORTS}
    if (
        compact.complete(k) != answers["boundary"]
        or compact.complete(k, constant=True) != answers["fixed"]
        or (any(answers.values()) and not anchor)
    ):
        raise ValueError("Wrong nominal assignment")
    return {"anchor": anchor, **answers}


def decision(rows, held, guards, rank, limits, legacy):
    """Confirm a policy on disjoint rows. The held data are used only after the choices."""
    target = minimal.Target(tuple(limits), tuple(rank[:2]))
    pilot = rows[:3]
    plan = deadlines.plan(pilot, target, rank)
    if plan is None:
        return {"choice": 0, "cost": 21}
    choices = pc.proposals(pilot, target, rank, allow_open=False)
    n = plan.design.n
    confirmation = (
        grade_study.schedule(n, rows[:10], rows[10:-10], rows[-10:]) if legacy else rows[3 : 3 + n]
    )
    if len({r.token for r in pilot + confirmation + held}) != 3 + n + len(held):
        raise ValueError("Request reuse or missing confirmation")
    issued = verdicts(plan, confirmation, choices, target, guards, plan.design.k)
    support = verdicts(plan, held, choices, target, guards, len(held) // 2 + 1)
    cost = 21 + n * len(plan.arms)
    if cost > 80:
        raise ValueError("Unexpected trial budget")
    return {
        "choice": plan.rule.default,
        "cases": [list(t) for t in plan.rule.cases],
        "cost": cost,
        "issued": issued,
        "held": support,
    }


def episode(source, spec, st, extra, at, cutoffs):
    sql_job = source == "paths"
    if sql_job:
        _, c, guard, (chart, _, rows, held, _) = extra
        aligned = chart.first()
        group = (
            ("sham_hot" if spec["hot"] else "sham")
            if spec["sham"]
            else ("hot" if spec["hot"] else "standard")
        )
        limits = chart.limits
    else:
        c, rows, held = extra
        guard = dict.fromkeys(range(8), True)
        group = "standard" if spec["kind"] in otava_study.PRIMARY else spec["kind"]
        limits = tuple((1.5 * st.expected[0]).tolist())
    starts = {
        "job": at["job"],
        "hunter": at["hunter"],
        "bayes": otava_study.posterior(st.times / st.expected),
        "cusum": st.first("combined", "cusum", c),
        "time": st.first("combined", "contract", 1),
    }
    if sql_job:
        starts.update(aligned=aligned, timing_rank=aligned, schema_rank=aligned)
    windows = {}
    for key, args in METHODS.items():
        trace, count, constants = scores(st, *args)
        windows[key] = [count, constants]
        starts[key] = next((i for i, value in trace if value > cutoffs[key]), None)

    selected = {}
    cache = {}
    for key, t in starts.items():
        rank = ()
        if t is not None and t >= spec["change"]:
            if sql_job:
                method = {"timing_rank": "time", "schema_rank": "order"}.get(key, "plan")
                rank = chart.propose(t, spec["edit"]).orders[method][:3]
            else:
                rank = st.rank(t)
            if rank not in cache:
                cache[rank] = decision(rows, held, guard, rank, limits, not sql_job)
        selected[key] = {"at": t, "rank": list(rank), **cache.get(rank, {})}
    return {
        "index": spec["index"],
        "group": group,
        "switch": spec["change"],
        "algorithms": selected,
        "window_counts": windows,
    }


def success(row, method="boundary"):
    return row.get("issued", {}).get(method, False) and row["held"][method]


def compare(episodes, baseline):
    results = {}
    for key in episodes[0]["algorithms"]:
        values = [e["algorithms"][key] for e in episodes]
        deltas = [
            x["at"] - e["switch"]
            for x, e in zip(values, episodes, strict=True)
            if x["at"] is not None and x["at"] >= e["switch"]
        ]
        if sum(bool(x["rank"]) for x in values) != len(deltas):
            raise ValueError("An abstention was scored")
        pair = Counter(
            (success(x), success(e["algorithms"][baseline]))
            for x, e in zip(values, episodes, strict=True)
        )
        absent = sum(x["at"] is None for x in values)
        results[key] = {
            "n": len(values),
            "early": len(values) - absent - len(deltas),
            "absent": absent,
            "timely": len(deltas),
            "lag": statistics.median(deltas) if deltas else None,
            "nominees": sum(bool(x.get("choice")) for x in values),
            "calls": sum(x.get("cost", 0) for x in values),
            "issued": sum(x.get("issued", {}).get("boundary", False) for x in values),
            **{method: sum(success(x, method) for x in values) for method in ("anchor", *REPORTS)},
            "gain": pair[True, False],
            "loss": pair[False, True],
            "both": pair[True, True],
            "neither": pair[False, False],
        }
        if key in METHODS:
            results[key]["windows"] = sum(e["window_counts"][key][0] for e in episodes)
            results[key]["constant_channels"] = sum(e["window_counts"][key][1] for e in episodes)
    return results


def check(root, source, groups):
    sql_job = source == "paths"
    original = json.loads((root / "otava" / (source + ".json")).read_text())
    for group, report in groups.items():
        ref = original["groups"][group + ("/job" if sql_job else "/local")]
        for name, data in ref.items():
            if name not in report:
                continue
            new = report[name]
            if any(new[key] != data[key] for key in ("early", "absent", "timely")):
                raise ValueError("Alarm no longer matches the original study")
            if not sql_job and new["anchor"] != data["supported"]:
                raise ValueError("Changed original stage support")


def analyze(root, source, calibrated):
    methods, info = calibrated
    records = [
        episode(source, s, st, extra, at, methods)
        for s, st, extra, _, at in otava_trial.stream(root, root / "otava", source)
    ]
    if len({e["index"] for e in records}) != otava_trial.COUNTS[source]:
        raise ValueError("Repeated release")
    base = "aligned" if source == "paths" else "time"
    grouped = {
        group: compare([e for e in records if e["group"] == group], base)
        for group in sorted({e["group"] for e in records})
    }
    check(root, source, grouped)
    return records, {"reference": base, "calibration": info, "groups": grouped}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/alarm-rules"))
    cli.add_argument("--source", choices=SOURCES, action="append")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        args.out.mkdir(exist_ok=True, parents=True)
    thresholds = {}
    for source in args.source or SOURCES:
        sql_job = source == "paths"
        if sql_job not in thresholds:
            thresholds[sql_job] = calibrate(args.root, sql_job)
        records, summary = analyze(args.root, source, thresholds[sql_job])
        data = args.out / (source + ".jsonl.gz")
        result = args.out / (source + ".json")
        if args.verify:
            with gzip.open(data, "rt") as f:
                if [json.loads(row) for row in f] != records:
                    raise ValueError("Stored alarm outcomes do not match the evidence")
            if json.loads(result.read_text()) != summary:
                raise ValueError("Changed comparison")
        else:
            if data.exists() or result.exists():
                raise FileExistsError("Choose a new destination")
            with gzip.open(data, "xt") as f:
                for item in records:
                    f.write(json.dumps(item, separators=(",", ":"), allow_nan=False) + "\n")
            result.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
        print(
            source, {k: v["boundary"] for k, v in summary["groups"]["standard"].items()}, flush=True
        )


if __name__ == "__main__":
    main()
