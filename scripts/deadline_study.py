"""Rebuild and assess a preselected rule for every assignment of stage deadlines."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

import catalog_trial
import duck_trial
import grade_study
import path_trial
import pilot_study as original
import replication_study
from deadline_reference import Reference

from kernsight import deadlines as dd
from kernsight import minimal, ranges
from kernsight.monitor import Stream

SIZES = {
    "discovery": 560,
    "original": 448,
    "one": 448,
    "pipelines": 360,
    "catalog": 576,
    "paths": 1152,
    "duck": 70,
}


def _source(root, source):
    if source != "discovery":
        yield from replication_study.cases(root, source)
    else:
        with gzip.open(root / "mixed/mixed.jsonl.gz", "rt") as f:
            for spec, line in zip(original.mixed.schedule(), f, strict=True):
                trace, batches = original.mixed.inspect_record(json.loads(line), spec)
                first, second, last, held = ([original.block(x) for x in b] for b in batches)
                yield spec, (trace, first + second + last, held)


def _matched(spec, group, active, limits, rank, rows, guard, held, legacy=False):
    info = {"index": spec["index"], "group": group, "active": bool(active)}
    if not active:
        return info
    target = minimal.Target(tuple(limits), tuple(rank[:2]), local=True)
    answer, fixed = decision(rows, target, rank, guard, legacy)
    if fixed is None:
        return {**info, **answer}
    if len({x.token for x in rows + held}) != len(rows) + len(held):
        raise ValueError("Assessment must be separate from all decision inputs")
    check = assessment(fixed, held, guard, answer["level"])
    return {**info, **answer, **check}


def record(p, data, k):
    panel = dd.Panel(p, *data)
    direct = panel.level(k)
    same = panel.level(k, constant=True)
    ref = Reference(p, *data)
    for flag, level in ((False, direct), (True, same)):
        ref.verify(panel, k, level, constant=flag)
    if (direct >= 0) != (same >= 0):
        raise ValueError("Policy changed the anchor")
    # Verify the original fixed-policy result against the earlier independent range code.
    rows, guard = data
    geometry = ranges.Geometry(sum(p.limits), p.limits, local=True)
    prior = ranges.dense(geometry, p.rule.default, rows, k) if guard[p.rule.default] else -1
    if same != prior:
        raise ValueError("Reference disagrees with the earlier constant approach")
    return panel, ref, direct, same


def decision(rows, target, rank, guard, legacy):
    """No assessment input enters pilot, label order, verification or veto."""
    p = dd.plan(rows[:3], target, rank)
    if not p:
        return {"cost": 12 if len(rank) == 2 else 21}, None
    n, k = p.design.n, p.design.k
    if legacy:
        fresh = grade_study.schedule(n, rows[:10], rows[10:-10], rows[-10:])
    else:
        fresh = rows[3 : 3 + n]
    fresh = [r.restrict(p.arms) for r in fresh]
    test = p.confirm(fresh, guard)
    panel, ref, level, same = record(p, (fresh, guard), k)
    adjusted = ranges.threshold(n, 2 ** len(target.limits))
    if (
        panel.complete(adjusted) != ref.check(adjusted)
        or level != test.level
        or any(
            test.recommend(j) != (a if level >= 1 or (level == 0 and j == p.rule.all) else 0)
            for j, a in ref.choices.items()
        )
    ):
        raise ValueError("Policy validation failed")
    endpoints = ref.check(k, endpoints=True) and all(panel.good[a] for a in p.rule.outputs)
    if level >= 1 and not endpoints:
        raise ValueError("A full certificate missed an endpoint")
    return {
        "mask": p.rule.default,
        "cases": [list(pair) for pair in p.rule.cases],
        "single_gate": p.rule.single_gate,
        "goals": p.rule.all + 1,
        "simplified": sum(m != p.rule.default for m in ref.choices.values()),
        "n": n,
        "k": k,
        "cost": test.cost,
        "level": level,
        "constant": same,
        "endpoints": endpoints,
        "bonferroni": panel.complete(adjusted),
        "bonferroni_k": adjusted,
    }, p


def assessment(fixed, rows, guard, report):
    k = len(rows) // 2 + 1
    _, ref, level, same = record(fixed, (rows, guard), k)
    count = ref.eligible(k)
    issues = ref.audit(0)
    if (issues.get("supported", 0) == len(ref.masks)) != (level >= 1):
        raise ValueError("Audit inconsistent with support")
    return {
        "held_k": k,
        "held_level": level,
        "held_constant": same,
        "eligible": count,
        "held": issues,
        "held_at_report": ref.audit(report - 1) if report >= 1 else {},
    }


def panels(root, source):
    """Yield recorded schedules and disjoint assessments for external replays."""
    if source in ("discovery", "original", "one"):
        for spec, (trace, rows, held) in _source(root, source):
            st = Stream.from_records(trace)
            t = st.first("combined", "contract", 1)
            active = t is not None and t >= spec["change"]
            rank = st.rank(t) if active else ()
            limits = (1.5 * st.expected[t]).tolist() if active else ()
            group = "standard" if spec["kind"] in original.PRIMARY else spec["kind"]
            yield (
                spec,
                group,
                active,
                limits,
                rank,
                rows,
                dict.fromkeys(range(8), True),
                held,
                True,
            )
    elif source == "pipelines":
        with gzip.open(root / "pipelines/pipelines.jsonl.gz", "rt") as f:
            for s, line in zip(original.linked.schedule(), f, strict=True):
                trace, batches, guard = original.linked.decode(json.loads(line), s)
                _, enabled, goal = original.linked.setup(s, trace)
                first, last, held = ([original.block(r) for r in group] for group in batches)
                group = "standard" if s["rep"] < 4 else "sham"
                # The recorded actions are indexed by projection rank, not absolute stage.
                yield (
                    s,
                    group,
                    enabled,
                    goal.limits,
                    (0, 1),
                    first + last,
                    dict(enumerate(guard)),
                    held,
                    True,
                )
    elif source == "catalog":
        for s, _, guard, (alarm, _, rows, held) in catalog_trial.stream(root / source):
            active = alarm.alarm is not None and alarm.alarm >= s["change"]
            rank = alarm.orders["plan"][:3] if active else ()
            group = "sham" if s["sham"] else s["mode"]
            yield (s, group, active, alarm.limits, rank, rows, guard, held)
    elif source == "duck":
        for s, _, (t, rank, target, _, rows, edge, held) in duck_trial.stream(root / source):
            active = t is not None and t >= s["change"]
            guard = {m: all(r.valid[m] for r in edge) for m in range(7)}
            group = "sham" if s["sham"] else "standard"
            yield (s, group, active, target.limits, rank, rows, guard, held)
    elif source == "paths":
        for s, _, _, guard, (chart, _, rows, held, _) in path_trial.stream(root / source):
            t = chart.first("aligned")
            active = t is not None and t >= s["change"]
            rank = chart.propose(t, s["edit"]).orders["plan"][:3] if active else ()
            group = (
                ("sham_hot" if s["hot"] else "sham")
                if s["sham"]
                else ("hot" if s["hot"] else "standard")
            )
            yield (s, group, active, chart.limits, rank, rows, guard, held)
    else:
        raise ValueError("Unknown source")


def observations(root, source):
    for args in panels(root, source):
        yield _matched(*args)


def summary(rows):
    picks = [r for r in rows if "mask" in r]
    issued = {
        key: []
        for key in (
            "anchor",
            "all",
            "conditional",
            "gate",
            "five",
            "constant",
            "fixed5",
            "correction",
            "endpoints",
        )
    }
    counts = Counter()
    losses = Counter()
    for r in picks:
        ll, held = r["level"], r["held_level"]
        same, held_same = r["constant"], r["held_constant"]
        for k, v in {
            "anchor": (ll >= 0, held >= 0),
            "all": (ll >= 1, held >= 1),
            "conditional": (ll >= 1 and bool(r["cases"]), held >= 1),
            "gate": (ll >= 1 and bool(r["single_gate"]), held >= 1),
            "five": (ll >= 501, held >= 501),
            "constant": (same >= 1, held_same >= 1),
            "fixed5": (same >= 501, held_same >= 501),
            "correction": (r["bonferroni"], held >= 1),
            "endpoints": (r["endpoints"], held >= 1),
        }.items():
            if v[0]:
                issued[k].append(v[1])
        left = ll >= 1 and held >= 1
        right = same >= 1 and held_same >= 1
        counts["gain"] += int(left and not right)
        counts["loss"] += int(right and not left)
        counts["both"] += int(left and right)
        counts["exact"] += int(ll >= 0 and held >= ll)
        counts["exact_all"] += int(ll >= 1 and held >= ll)
        counts["exact_fixed"] += int(same >= 1 and held_same >= same)
        counts["pairs"] += int(ll >= 0 and r["mask"].bit_count() == 2)
        counts["supported_pairs"] += int(ll >= 0 and r["mask"].bit_count() == 2 and held >= 0)
        counts["some_rule"] += int(r["eligible"] == r["goals"])
        counts["assigned"] += int(held >= 1)
        counts["known_lost"] += int(ll == 0 and held >= 1)
        counts["kept_subsets"] += r["simplified"] if left else 0
        counts["coverage"] += r["goals"] if left else 0
        if ll >= 1 and held < 1:
            failures = {k for k in r["held"] if k != "supported"}
            losses["+".join(sorted(failures))] += 1
    return {
        "n": len(rows),
        "timely": sum(r["active"] for r in rows),
        "picks": len(picks),
        "executions": sum(r.get("cost", 0) for r in rows),
        "claims": {k: [len(x), sum(x)] for k, x in issued.items()},
        "contrast": dict(counts),
        "reasons": dict(losses),
    }


def study(root, source):
    rows = list(observations(root, source))
    if len(rows) != SIZES[source] or len({r["index"] for r in rows}) != len(rows):
        raise ValueError("Incomplete or duplicate episodes")
    doc = {
        g: summary([r for r in rows if r["group"] == g]) for g in sorted({r["group"] for r in rows})
    }
    if source == "catalog":
        doc["standard"] = summary([r for r in rows if r["group"] != "sham"])
    return doc, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("results"))
    parser.add_argument("--out", type=Path, default=Path("runs/deadlines"))
    parser.add_argument("--source", choices=SIZES, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    summary_path = args.out / (args.source + ".json")
    records_path = args.out / (args.source + ".json.gz")
    doc, rows = study(args.root, args.source)
    if args.verify:
        with gzip.open(records_path, "rt") as file:
            if doc != json.loads(summary_path.read_text()) or rows != json.load(file):
                raise ValueError("Archived decisions disagree")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        content = json.dumps(rows, separators=(",", ":"), allow_nan=False).encode()
        with records_path.open("xb") as out:
            out.write(gzip.compress(content, mtime=0))
        with summary_path.open("x") as out:
            json.dump(doc, out, allow_nan=False, indent=2)
            out.write("\n")
    print(args.source, doc["standard"], flush=True)


if __name__ == "__main__":
    main()
