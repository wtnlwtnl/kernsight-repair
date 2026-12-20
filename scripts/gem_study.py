"""Independent integer evaluation of single-use nested-archive decisions."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from itertools import product
from pathlib import Path
from statistics import median

import gem_trial as trial

from kernsight import serial

METHODS = ("rule", "fixed", "switch")
RANKS = ("projection", "time", "source", "squared")
MASKS = range(4)
OPTIONS = (1, 2, 3)


def pass_at(block, arm, mask, twice, r=0):
    """Hard corner for r > 0, easy for r < 0. Failure after valid checks only."""
    step = block.elapsed[arm]
    elapsed = sum(step)
    return (
        10000 * elapsed < (8000 - r) * sum(block.elapsed[0])
        and 20000 * elapsed <= (15000 - r) * sum(twice)
        and all(20000 * x <= (15000 - r) * twice[i] for i, x in enumerate(step) if mask & (1 << i))
    )


def terms(block, mapping, twice, r):
    result = []
    for j, action in enumerate(mapping):
        result.append(pass_at(block, action, j, twice, r))
        if action == 3:
            result.extend(not pass_at(block, part, j, twice, -r) for part in (1, 2))
    return result


def counts(blocks, mapping, twice, r=0):
    tab = [terms(row, mapping, twice, r) for row in blocks]
    return min(sum(col) for col in zip(*tab, strict=True)), sum(map(all, tab))


def arm_map(plan):
    return [plan.rule.lookup(j) for j in MASKS]


def direct(blocks, mapping, twice, t, columns):
    n = len(blocks)
    # Re-evaluate the order statistics with a search on the count threshold
    # per resolution, without using the sorted integer row endpoints.
    if n == 26:
        levels = ((20, 500), (21, 1)) if t <= 15 else ((21, 100), (22, 1))
    elif n == 13:
        cap = 16 if t <= 15 else 12 if t <= 18 else 4
        levels = ((12 if columns <= cap else 13, 1),)
    else:
        raise ValueError("Invalid confirmation size")
    best = 0
    for k, step in levels:
        lo, hi = 0, 2000 // step + 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if counts(blocks, mapping, twice, mid * step)[1] >= k:
                lo = mid
            else:
                hi = mid
        best = max(best, lo * step)
    return best


def result(case, name, calls_by_phase):
    plan = case.plans.get(name)
    calls = calls_by_phase["pilot"]
    if plan:
        calls += calls_by_phase["confirm"]
    info = {
        "pilot": bool(case.candidate),
        "eligible": bool(plan),
        "calls": calls,
        "issued": False,
        "opposite": False,
        "held": False,
        "conditional": False,
        "held_positive": False,
        "held_five": False,
    }
    if name not in case.results:
        return info
    report = case.results[name]
    d = report.nominal.design
    mapping = arm_map(plan)
    twice = case.reference.twice
    k, _ = counts(case.rows, mapping, twice)
    level = int(k >= d.average) + int(k >= d.opposite)
    radius = direct(case.rows, mapping, twice, case.alarm, d.columns) if level else 0
    if (
        d.columns != serial.size(plan.rule)
        or k != report.nominal.minimum
        or level != report.nominal.level
        or report.radius_bp != radius
        or calls != 64
    ):
        raise ValueError("Different integer decision")
    issued = bool(level)
    info.update(
        mapping=mapping,
        columns=d.columns,
        threshold=d.average,
        observed=k,
        issued=issued,
        opposite=level == 2,
        radius=radius,
        conditional=issued and len(set(mapping)) > 1,
    )
    if any(len(rows) != 20 for rows in case.held):
        return info
    sides = []
    for rows in case.held:
        sides.append(
            {
                "separate": counts(rows, mapping, twice)[0],
                "endpoint": counts(rows, mapping, twice, radius)[1],
                "five": counts(rows, mapping, twice, 500)[1],
            }
        )
    info["orders"] = sides
    info["held"] = issued and all(s["separate"] >= 11 for s in sides)
    info["held_positive"] = radius > 0 and all(s["endpoint"] >= 11 for s in sides)
    info["held_five"] = radius >= 500 and all(s["five"] >= 11 for s in sides)
    if (info["held_positive"] or info["held_five"]) and not info["held"]:
        raise ValueError("Missing nominal support")
    return info


def diagnostic(case, spec):
    """Actions judged only after all proposals, including opportunities after silence."""
    first, last = case.held
    for a, b in zip(first, last, strict=True):
        if a.token != b.token or a.order[0] != 0 or a.order != b.order[::-1]:
            raise ValueError("Unmatched assessment orders")
    twice = case.reference.twice
    rates = {}
    eligible = []
    for j in MASKS:
        hits = {
            z: [sum(pass_at(row, z, j, twice) for row in side) for side in case.held]
            for z in OPTIONS
        }
        rates[str(j)] = {str(k): v for k, v in hits.items()}
        eligible.append(
            [
                a
                for a in OPTIONS
                if min(hits[a]) >= 11 and (a != 3 or all(max(hits[b]) < 10 for b in (1, 2)))
            ]
        )

    def can_switch(mapping):
        if len(set(mapping)) == 1:
            return True
        return any(
            all(action == mapping[3 if j & bit else 0] for j, action in enumerate(mapping))
            for bit in (1, 2)
        )

    table = list(product(*eligible))
    shares = [
        median(
            (sum(r.elapsed[0]) - sum(r.elapsed[a])) / sum(r.elapsed[0])
            for side in case.held
            for r in side
        )
        for a in OPTIONS
    ]
    diag = {
        "hits": rates,
        "options": eligible,
        "any": bool(table),
        "fixed": any(len(set(m)) == 1 for m in table),
        "switch": any(can_switch(m) for m in table),
        "savings": shares,
        "ranking": {},
    }
    for tag, j in (("job", 0), ("all", 3)):
        full = min(rates[str(j)]["3"]) >= 11
        smaller = any(a in (1, 2) for a in eligible[j])
        diag[tag] = {"full": full, "smaller": smaller, "redundant": smaller and full}
    if case.active:
        outer, inner = spec["stages"]
        top = {
            "projection": 1 << case.first["projection"][0],
            "time": 1 << case.first["time"][0],
            "source": 2,
            "squared": 1 if outer["squared"] >= inner["squared"] else 2,
        }
        for name, arm in top.items():
            diag["ranking"][name] = {
                "arm": arm,
                "job": arm in eligible[0],
                "all": arm in eligible[3],
                "faster": shares[arm - 1] > shares[2 - arm],
                "tie": shares[arm - 1] == shares[2 - arm],
            }
    return diag


def audit(i, job, case, logs, spec):
    item, sham, m = job
    info = {
        "id": i,
        "name": item["name"],
        "group": item["group"],
        "sham": sham,
        "m": m,
        "bytes": item.get("bytes", 0),
    }
    if case is None:
        info["excluded"] = spec["excluded"]
        return info
    calls = Counter()
    costs = Counter()
    phase_ns = Counter()
    max_rss = 0
    for record in logs:
        phase = record["key"][4]
        for raw in record.get("values", []):
            calls[phase] += 1
            costs[phase] += raw["elapsed"]
            if raw["status"] == "ok":
                max_rss = max(max_rss, raw["metrics"]["rss"])
                phase_ns[phase] += sum(x["ns"] for x in raw["metrics"]["stages"])
    t = case.alarm
    votes = case.votes
    expected = next(
        (
            i
            for i in range(8, len(votes) + 1)
            if all(votes[i - 8 : i]) or (i >= 11 and sum(votes[i - 11 : i]) >= 10)
        ),
        None,
    )
    if t != expected or case.active != bool(t and t > m) or (t and t != len(votes)):
        raise ValueError("Incorrect first alarm")
    if not case.failure and (
        calls["warm"] != 16
        or calls["monitor"] != 2 * (t or 24)
        or calls["pilot"] != 12 * int(case.active)
        or calls["confirm"] != 52 * int(bool(case.plans))
        or calls["assess"] != 160 * int(not sham)
    ):
        raise ValueError("Unexplained execution count")
    info.update(
        alarm=t,
        early=t is not None and t <= m,
        active=case.active,
        votes=votes,
        calls=dict(calls),
        elapsed_ns=dict(costs),
        internal_ns=dict(phase_ns),
        peak_kib=max_rss,
        failure=case.failure,
    )
    if sham:
        return info
    info["proposal"] = case.candidate.rule.default if case.candidate else 0
    info["methods"] = {method: result(case, method, calls) for method in METHODS}
    if not case.failure:
        info["reference"] = case.reference.twice
        info["after"] = diagnostic(case, spec)
        for record in info["methods"].values():
            if record["issued"]:
                expected = all(
                    k in possible
                    for k, possible in zip(record["mapping"], info["after"]["options"], strict=True)
                )
                if expected != record["held"]:
                    raise ValueError("Conflicting assessment check")
    return info


def summarize(rows):
    cohort = [r for r in rows if not r["sham"]]
    valid = [r for r in cohort if "failure" in r]
    controls = [r for r in rows if r["sham"] and "failure" in r]
    assessed = [r["after"] for r in valid if "after" in r]
    lag = [r["alarm"] - r["m"] for r in valid if r["active"]]
    sham = sum(r["sham"] for r in rows)
    out = {
        "cases": len(cohort),
        "excluded": len(cohort) - len(valid),
        "shams": sham,
        "shams_excluded": sham - len(controls),
        "sham_alerts": sum(r["early"] for r in controls),
        "early": sum(r["early"] for r in valid),
        "timely": len(lag),
        "median_lag": median(lag) if lag else None,
        "silent": sum(r["alarm"] is None and len(r["votes"]) == 24 for r in valid),
        "failures": [(r["id"], r["failure"]) for r in rows if r.get("failure")],
        "proposals": dict(Counter(str(r["proposal"]) for r in valid)),
        "assessed": len(assessed),
        "difference_needed": sum(d["any"] and not d["fixed"] for d in assessed),
        "multiple_needed": sum(d["any"] and not d["switch"] for d in assessed),
        **{q: sum(d[q] for d in assessed) for q in ("any", "fixed", "switch")},
        **{
            q: {k: sum(d[q][k] for d in assessed) for k in ("full", "smaller", "redundant")}
            for q in ("job", "all")
        },
    }
    for key in ("calls", "elapsed_ns", "internal_ns"):
        out[key] = dict(sum((Counter(r[key]) for r in rows if key in r), Counter()))
    out["peak_kib"] = max((r["peak_kib"] for r in rows if "peak_kib" in r), default=0)
    ranked = [d["ranking"] for d in assessed if d["ranking"]]
    out["ranked"] = len(ranked)
    out["rank"] = {
        name: {
            field: sum(x[name][field] for x in ranked) for field in ("job", "all", "faster", "tie")
        }
        for name in RANKS
    }

    out["methods"] = {}
    supported = {}
    for method in METHODS:
        data = [r["methods"][method] | {"name": r["name"]} for r in valid]
        supported[method] = {x["name"] for x in data if x["held"]}
        info = {
            key: sum(x[key] for x in data)
            for key in (
                "pilot",
                "eligible",
                "calls",
                "issued",
                "opposite",
                "held",
                "conditional",
                "held_positive",
                "held_five",
            )
        }
        info.update(
            conditional_held=[x["name"] for x in data if x["conditional"] and x["held"]],
            singleton_held=sum(x["held"] and x["mapping"][-1] != 3 for x in data),
            positive=sum(x.get("radius", 0) > 0 for x in data),
            five=sum(x.get("radius", 0) >= 500 for x in data),
            opposite_held=sum(x["opposite"] and x["held"] for x in data),
            unsupported=[x["name"] for x in data if x["issued"] and not x["held"]],
        )
        out["methods"][method] = info

    out["comparisons"] = {
        k: {
            "gain": sorted(supported["rule"] - supported[k]),
            "loss": sorted(supported[k] - supported["rule"]),
        }
        for k in ("fixed", "switch")
    }
    return out


def study(out, language):
    archive = json.loads((out / "inputs.json").read_text())
    rows = []
    for i, job, case, logs in trial.stream(out, language):
        rows.append(audit(i, job, case, logs, archive[job[0]["name"]]))
    groups = {
        k: summarize([r for r in rows if r["group"] == k])
        for k in sorted({r["group"] for r in rows})
    }
    groups["bands"] = summarize([r for r in rows if r["group"] != "popular"])
    if groups["popular"]["cases"] != 100 or groups["bands"]["cases"] != 60:
        raise ValueError("Cohort mismatch")
    return {"records": rows, "groups": groups}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=trial.data.OUT)
    cli.add_argument("--language", type=Path, default=Path("runs/language"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    doc = study(args.out, args.language)
    dest = args.out / "study.json"
    if args.verify:
        if json.loads(dest.read_text()) != json.loads(json.dumps(doc)):
            raise ValueError("Different gem decisions")
    else:
        trial.data.save(dest, doc)
    for group, v in doc["groups"].items():
        main = v["methods"]["rule"]
        print(
            group,
            v["cases"],
            v["timely"],
            main["issued"],
            main["held"],
            main["conditional_held"],
            v["failures"],
        )
