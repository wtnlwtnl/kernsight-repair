"""Factor detection, localization and reversible decisions on complete Sakila trials."""

from __future__ import annotations

import argparse
import csv
import json
import statistics as stats
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import catalog_study as cs
import path_trial as pt

from kernsight import four_edits, pilot, ranges
from kernsight.access_paths import RULES
from kernsight.minimal import Target
from kernsight.range_dispatch import Result

TESTS = (*RULES, "cusum", "marked", "always")
METHODS = ("live", *TESTS, "projection", "static", "order", "first", "triple", "full")
GROUPS = ("standard", "hot", "sham", "sham_hot")
FIVE = 501


@dataclass(frozen=True)
class Status:
    correct: bool
    hits: int
    meets: bool
    supported: int
    excess: bool
    hidden: bool
    local: bool
    tight: bool
    loose: bool


def classify(rows, target, guard):
    """A complete lower ideal is needed, including all nonempty proper subsets."""
    if len(rows) != 64 or len({r.token for r in rows}) != len(rows) or target.local:
        raise ValueError("Need 64 new requests at the job target")
    geom = ranges.Geometry.from_target(target)
    ids = set(rows[0].order)
    if any(set(r.order) != ids for r in rows) or any(
        not set(pilot.subsets(m)) <= ids for m in ids if m
    ):
        raise ValueError("Assessment needs all smaller actions on every input")
    k = 33
    passes, fails, upper, lower = {}, {}, {}, {}
    for m in ids - {0}:
        u, v = [], []
        for r in rows:
            a, b, _ = geom.score(r.elapsed[0], r.elapsed[m])
            if (a >= 0) != target.timely(r.elapsed[0], r.elapsed[m]):
                raise ValueError("Wrong job target")
            u.append(a if r.valid[m] else -1)
            v.append(b if r.valid[m] else -1)
        passes[m], fails[m] = u, v
        valid = bool(guard[m]) and all(r.valid[m] for r in rows)
        upper[m] = ranges.kth(u, k) if valid else -1
        lower[m] = ranges.kth(v, k)
    observations = {}
    for m, limit in upper.items():
        ok = bool(guard[m]) and all(r.valid[m] for r in rows)
        proper = tuple(pilot.subsets(m))[1:]
        positive = min((limit, *(lower[x] for x in proper)))
        meets = limit >= 0
        excess = meets and any(upper[x] >= 0 for x in proper)
        hidden = excess and all(upper[x] < 0 for x in proper if x.bit_count() == m.bit_count() - 1)
        observations[m] = Status(
            ok,
            sum(a >= 0 for a in passes[m]),
            meets,
            positive,
            excess,
            hidden,
            limit >= 1,
            limit >= FIVE,
            ok and sum(b < FIVE for b in fails[m]) >= k,
        )
        if positive >= 0 and (not meets or excess):
            raise ValueError("Inconsistent support")
    return observations


def profile(ref):
    d = {}
    for flag in ("meets", "local", "tight", "loose"):
        feasible = {m for m, a in ref.items() if getattr(a, flag)}
        minima = {m for m in feasible if not any(m != x and m & x == x for x in feasible)}
        d[flag + "_size"] = min((m.bit_count() for m in feasible), default=0)
        for s in range(1, 5):
            d[f"{flag}_minimal_{s}"] = sum(m.bit_count() == s for m in minima)
    d.update(
        hidden=sum(a.hidden for a in ref.values()),
        hidden_episode=any(a.hidden for a in ref.values()),
        box=any(a.supported >= FIVE for a in ref.values()),
        supported=any(a.supported >= 0 for a in ref.values()),
    )
    return d


def positions(chart, change, cut):
    return {
        **{r: chart.first(r) for r in RULES},
        "cusum": chart.stream.first("combined", "cusum", cut),
        "marked": chart.first("time", start=change + 1),
        "always": change + 1,
    }


def decisions(chart, s, cut, guard, dense, live):
    positions_by_policy = positions(chart, s["change"], cut)
    pending = {}
    for key in METHODS:
        t = positions_by_policy.get(key, positions_by_policy["aligned"])
        if t is None or t < s["change"]:
            if key == "live" and live is not None:
                raise ValueError("Unexpected physical result")
            yield key, t, (), Result(0, -1, "no_alarm", 0, 0)
            continue
        plan = chart.propose(t, s["edit"])
        ranker = {"projection": "time", "static": "static", "order": "order"}.get(key, "plan")
        rank = plan.orders[ranker]
        target = plan.target
        if key == "live":
            if live is None:
                raise ValueError("Missing live result")
            action = live
        elif key == "first":
            # The generic direct-choice API takes a permutation of all slots.
            # Only rank[0] is tested. Unchanged slots are appended, never proposed.
            suffix = tuple(i for i in range(len(target.limits)) if i not in rank)
            action = cs.single(dense, rank + suffix, target, guard)
        elif key == "triple":
            action = four_edits.screen(dense, rank, target, guard)
        elif key == "full":
            action = four_edits.restore(dense, rank, target, guard)
        else:
            if rank not in pending:
                pending[rank] = cs.replay(dense, rank[:3], target, guard)
            action = pending[rank]
        if not 0 < action.cost <= action.full_cost <= 80:
            raise ValueError("Budget mismatch")
        yield key, t, rank, action


def active_arms(key, rank):
    if not rank:
        return ()
    if key == "triple":
        return pilot.family(rank, 3)
    if key == "full":
        return (sum(1 << i for i in rank),)
    if key == "first":
        return (1 << rank[0],)
    return pilot.family(rank[:3])


def outcomes(s, doc, cut, guard, data):
    chart, live, dense, held, extra = data
    if {r.token for r in dense} & {r.token for r in held + extra}:
        raise ValueError("Overlapping tickets")
    target = Target(chart.limits, tuple(s["edit"][:2]), local=False)
    ref = classify(held, target, guard)
    detail = profile(ref)
    group = (
        ("sham_hot" if s["hot"] else "sham") if s["sham"] else ("hot" if s["hot"] else "standard")
    )
    opportunity = {m for m, a in ref.items() if a.meets and m.bit_count() <= 2}
    q_ns = sum(sum(x[0]) for x in doc["trace"])
    plan_ns = sum(x[2] for x in doc["trace"])
    detail.update(job_ns=q_ns, plan_ns=plan_ns, requests=len(doc["trace"]), ratio=plan_ns / q_ns)
    rows = []
    blank = Status(False, 0, False, -1, False, False, False, False, False)
    for key, t, rank, r in decisions(chart, s, cut, guard, dense, live):
        timely = t is not None and t >= s["change"]
        active = active_arms(key, rank)
        m = r.retained
        a = ref.get(m, blank)
        if r.retained and not a.correct:
            status = "invalid"
        elif r.retained and not a.meets:
            status = "late"
        elif a.excess:
            status = "excess"
        elif a.meets and a.supported < 0:
            status = "unresolved"
        elif a.supported >= 0:
            status = "supported"
        else:
            status = "none"
        strict = tuple(pilot.subsets(m))[1:] if m else ()
        row = {
            "index": s["index"],
            "group": group,
            "policy": key,
            "old": s["old"],
            "current": s["current"],
            "change": s["change"],
            "alarm": t,
            "early": t is not None and t < s["change"],
            "missed": t is None,
            "timely": timely,
            "delay": t - s["change"] if timely else None,
            "opportunity": bool(opportunity),
            "eligible": timely and bool(opportunity),
            "first_feasible": bool(rank and ref[1 << rank[0]].meets),
            "covered": any(ref[x].meets for x in active),
            "covered_minimal": any(ref[x].meets and not ref[x].excess for x in active),
            "offered": bool(r.nominee),
            "nominee": r.nominee,
            "confirmed": r.level >= 0,
            "reason": r.reason,
            "cost": r.cost,
            "full_cost": r.full_cost,
            "kept": bool(m),
            "mask": m,
            "size": m.bit_count(),
            "level": r.level,
            "status": status,
            "hits": a.hits,
            "supported_level": a.supported,
            "minimal": a.meets and not a.excess,
            "supported": status == "supported",
            "range_ok": bool(m and a.supported >= r.level),
            "five": bool(m and r.level >= FIVE),
            "five_ok": bool(m and r.level >= FIVE and a.supported >= FIVE),
            "local_fail": bool(a.supported >= 0 and not a.local),
            "tight_fail": bool(a.supported >= 0 and not a.tight),
            "loose_excess": bool(a.supported >= 0 and any(ref[x].loose for x in strict)),
            "first": rank[0] if rank else None,
        }
        if key == "live" and m:
            short = classify(extra, target, guard)[m]
            detail.update(
                short_supported=short.supported >= 0,
                short_range=short.supported >= r.level,
                short_five=r.level >= FIVE and short.supported >= FIVE,
                long_only=a.supported >= 0 > short.supported,
                short_only=short.supported >= 0 > a.supported,
                short_hits=short.hits,
                gain_hits=short.hits - a.hits,
            )
        rows.append(row)
    return group, detail, rows


def summarize(rows):
    counts = {
        k: sum(r[k] for r in rows)
        for k in (
            "early",
            "missed",
            "timely",
            "opportunity",
            "eligible",
            "first_feasible",
            "covered",
            "covered_minimal",
            "offered",
            "confirmed",
            "cost",
            "full_cost",
            "kept",
            "minimal",
            "supported",
            "range_ok",
            "five",
            "five_ok",
            "local_fail",
            "tight_fail",
            "loose_excess",
        )
    }
    delays = [r["delay"] for r in rows if r["timely"]]
    return {
        "episodes": len(rows),
        **counts,
        "lag_median": stats.median(delays) if delays else None,
        "lag_sum": sum(delays),
        "outcomes": dict(Counter(r["status"] for r in rows)),
        "decisions": dict(Counter(r["reason"] for r in rows)),
        "by_size": {
            str(size): {
                "kept": sum(r["size"] == size for r in rows),
                "supported": sum(r["size"] == size and r["supported"] for r in rows),
            }
            for size in range(1, 5)
        },
    }


def paired(rows):
    baseline = rows["aligned"]
    counts = {}
    for key, group in rows.items():
        if len(baseline) != len(group) or any(
            r["index"] != s["index"] for r, s in zip(baseline, group)
        ):
            raise ValueError("Different episodes")
        score = Counter((r["supported"], s["supported"]) for r, s in zip(baseline, group))
        counts[key] = {
            "both": score[True, True],
            "aligned": score[True, False],
            "alternative": score[False, True],
            "neither": score[False, False],
        }
    return counts


def aggregate(details):
    total = {
        k: sum(row.get(k, 0) for row in details)
        for k in sorted(set().union(*details))
        if k != "ratio" and not k.endswith("_size")
    }
    dist = {
        k: {str(i): sum(row[k] == i for row in details) for i in range(5)}
        for k in ("meets_size", "tight_size", "loose_size", "local_size")
    }
    return {
        **total,
        **dist,
        "overhead": total["plan_ns"] / total["job_ns"],
        "median_ratio": stats.median([x["ratio"] for x in details]),
    }


def analyze(stream, file=None):
    details = {g: [] for g in GROUPS}
    methods = {g: {k: [] for k in METHODS} for g in GROUPS}
    writer = None
    cuts = set()
    for s, doc, cut, guard, data in stream:
        cuts.add(cut)
        g, d, rs = outcomes(s, doc, cut, guard, data)
        details[g].append(d)
        for row in rs:
            methods[g][row["policy"]].append(row)
            if file is not None:
                if not writer:
                    fields = list(d)
                    for name in (
                        "short_supported",
                        "short_range",
                        "short_five",
                        "long_only",
                        "short_only",
                        "short_hits",
                        "gain_hits",
                    ):
                        if name not in fields:
                            fields.append(name)
                    writer = csv.DictWriter(
                        file, fieldnames=[*row, *("study_" + k for k in fields)]
                    )
                    writer.writeheader()
                writer.writerow({**row, **{"study_" + k: v for k, v in d.items()}})
    if len(cuts) != 1 or sum(map(len, details.values())) != pt.COUNT:
        raise ValueError("Incomplete replay")
    groups = {}
    for g in GROUPS:
        groups[g] = {
            "reference": aggregate(details[g]),
            "decisions": {k: summarize(v) for k, v in methods[g].items()},
            "paired": paired(methods[g]),
        }
    return {"threshold": cuts.pop(), "groups": groups}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/paths"))
    cli.add_argument("--decisions", type=Path)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if args.decisions:
        with args.decisions.open("x", newline="") as f:
            study = analyze(pt.stream(args.out), f)
    else:
        study = analyze(pt.stream(args.out))
    path = args.out / "study.json"
    if args.verify:
        if json.loads(path.read_text()) != study:
            raise ValueError("Access-path outcomes changed")
    else:
        with path.open("x") as f:
            json.dump(study, f, allow_nan=False, indent=2)
            f.write("\n")
    for g, group in study["groups"].items():
        print(g, {k: r["supported"] for k, r in group["decisions"].items()})


if __name__ == "__main__":
    main()
