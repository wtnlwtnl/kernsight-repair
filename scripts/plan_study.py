"""Pilot timing sharing by query plan on the fixed Chinook and Sakila sample."""

from __future__ import annotations

import argparse
import gzip
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import catalog_trial as ct
import plan_shapes as shapes
import stage_study as base

from kernsight import pilot
from kernsight import plan_pilot as pp

THREE = ("plan", "reject", "indexes", "rare")
LABELS = ("plan", "indexes", "stage")


def vocabulary(record):
    result = {}
    for name, p in record["modes"].items():
        info = []
        for queries in p["plans"]:
            info.append(
                {
                    "plan": tuple(shapes.signature(r) for r in queries),
                    "indexes": tuple(shapes.subset(r, name) for r in queries),
                }
            )
        result[name] = info
    return result


def represent(case, table, rank):
    active = sum(1 << i for i in rank)
    states = defaultdict(dict)
    for m in (0, *pilot.family(rank)):
        x = table[ct.assigned(case.spec, m)]
        states["plan"][m] = x["plan"]
        states["indexes"][m] = tuple(u & active for u in x["indexes"])
        states["stage"][m] = tuple((m >> j) & 1 for j in range(len(x["plan"])))
    return states


def choices(schemes):
    # Work only from the compile-time signatures. No reference to outcomes.
    result = {}
    for limit in range(4, max(k[0] for k in schemes) + 1):
        for d in (3, 1):
            for p in range(limit, 2, -1):
                s = schemes[p, d] if p > 3 else schemes[3, 3]
                if s.feasible:
                    result[f"p{limit}d{d}"] = s
                    break
    return result


def pilots(selected, method):
    return [r.restrict(v) for r, v in zip(selected, method.rows, strict=True)]


def predict(c, scheme, cache, record, key, rare=False):
    views = pilots(c.rows[:3], scheme)
    for job in (False, True):
        name = ("job/" if job else "") + key
        pick = pp.choose(views, c.target, scheme, job=job, keep_rare=rare)
        if pick:
            plan = pick.rule
            tag = plan.rule, job, plan.cost
            if tag not in cache:
                cache[tag] = base.outcome(plan, c, False)
            record[name] = cache[tag]
        else:
            record[name] = {"cost": sum(len(t.order) for t in views)}


def errors(c, scheme, states):
    """Consult the omitted cells after every choice has already been scored."""
    labels = {k: tuple(zip(*(states[k][m] for m in scheme.versions), strict=True)) for k in LABELS}
    sparse = pilots(c.rows[:3], scheme)
    result = []
    for dense, row in zip(c.rows[:3], sparse, strict=True):
        if not all(dense.valid[a] for a in scheme.versions):
            raise ValueError("Invalid SQL pilot result")
        forecasts = {k: pp.estimate(row, scheme.versions, v) for k, v in labels.items()}
        for m in scheme.versions:
            if m in row.order:
                continue
            if m not in forecasts["plan"]:
                raise ValueError("Missing plan representative")
            result.append(
                [
                    sum(dense.elapsed[m]),
                    *(sum(f[m]) if m in f else None for f in forecasts.values()),
                ]
            )
    return result


def score(name, c, table, old):
    width = base.WIDE[name]
    if (
        old["eligible"] != c.active
        or old["rank"] != list(c.rank)
        or old["index"] != c.spec["index"]
    ):
        raise ValueError("The opportunities changed")
    prior = ("raw3", "pool3", *(f"pool{p}" for p in range(4, width + 1)))
    results = {prefix + k: old["methods"][prefix + k] for k in prior for prefix in ("", "job/")}
    row = {
        "index": old["index"],
        "series": name,
        "rank": list(c.rank),
        "eligible": bool(c.active),
        "methods": results,
        "local": None,
        "options": {},
        "width": {},
        "errors": {},
    }
    if not c.active:
        extras = (*THREE, *(f"p{p}d{d}" for p in range(4, width + 1) for d in (3, 1)))
        results.update({pre + k: {"cost": 0} for k in extras for pre in ("", "job/")})
        return row
    if old["invalid"]:
        raise ValueError("Unexpected original veto")
    pools = {}
    schemes = {}
    for p in range(3, width + 1):
        rank = tuple(c.rank[:p])
        pools[p] = represent(c, table, rank)
        for d in (3,) if p == 3 else (3, 1):
            s = pp.design(rank, pools[p]["plan"], d)
            schemes[p, d] = s
            row["options"][f"p{p}d{d}"] = {"local": s.local, "min": s.minimum, "ok": s.feasible}
    initial = schemes[3, 3]
    selected = choices(schemes)
    row["local"] = initial.local
    other = pp.design(c.rank[:3], pools[3]["indexes"])
    cache = {}
    predict(c, initial, cache, results, "plan")
    predict(c, initial, cache, results, "rare", True)
    predict(c, other, cache, results, "indexes")
    for pre in ("", "job/"):
        results[pre + "reject"] = results[pre + ("pool3" if initial.local else "raw3")]
    for key, v in selected.items():
        row["width"][key] = len(v.rank)
        predict(c, v, cache, results, key)
    for key, v in selected.items():
        row["errors"][key] = errors(c, v, pools[len(v.rank)])
    return row


def error_stats(items):
    out = {"omitted": len(items), "common": sum(None not in q for q in items)}
    for i, key in enumerate(LABELS, 1):
        given = [abs(math.log(q[i] / q[0])) for q in items if q[i]]
        joint = [abs(math.log(q[i] / q[0])) for q in items if None not in q]
        out[key] = {
            "missing": len(items) - len(given),
            "med_abs_log": statistics.median(given) if given else None,
            "common_med_abs_log": statistics.median(joint) if joint else None,
        }
    return out


def summarize(rows):
    if not rows:
        return {"n": 0}
    metrics = {}
    comparisons = {}
    active = [r for r in rows if r["eligible"]]
    first = active[0] if active else rows[0]
    if any(set(r["methods"]) != set(first["methods"]) for r in rows):
        raise ValueError("Different comparators")
    for k in first["methods"]:
        totals = Counter()
        pre = "job/" if k.startswith("job/") else ""
        ok = set()
        for row in rows:
            info = base.indicators(row, k)
            totals.update(info)
            if info["supported"]:
                ok.add(row["index"])
                a = row["methods"][k]["target"]
                first_three = sum(1 << v for v in row["rank"][:3])
                totals["beyond"] += bool(a & ~first_three)
        metrics[k] = dict(totals)
        comp = ["raw3", "pool3", "plan"]
        if k[len(pre) :].startswith("p") and k[len(pre) :][1:2] in ("4", "5"):
            comp.append("pool" + k[len(pre) + 1])
        for label in comp:
            other = pre + label
            if k == other:
                continue
            baseline = {r["index"] for r in rows if base.indicators(r, other)["supported"]}
            comparisons[k + " vs " + other] = {
                "gain": sorted(ok - baseline),
                "loss": sorted(baseline - ok),
            }
    counts = {}
    for k in first["options"]:
        counts[k] = {
            "minimum": dict(Counter(str(r["options"][k]["min"]) for r in active)),
            "feasible": sum(r["options"][k]["ok"] for r in active),
            "local": sum(r["options"][k]["local"] for r in active),
        }
        if k in first["width"]:
            counts[k]["width"] = dict(Counter(str(r["width"][k]) for r in active))
            counts[k]["error"] = error_stats([e for r in active for e in r["errors"][k]])
    return {
        "n": len(rows),
        "eligible": len(active),
        "coverage": counts,
        "methods": metrics,
        "pairs": comparisons,
    }


def run(root, out, verify):
    record, counts = shapes.read(root, out)
    tables = vocabulary(record)
    old = {}
    with gzip.open(root / "stage-pilot/cases.jsonl.gz", "rt") as f:
        for r in map(json.loads, f):
            if r["series"] in base.WIDE:
                old[r["series"], r["index"]] = r
    cases = defaultdict(list)
    for name, c in base.database_cases(root):
        cases[name].append(score(name, c, tables[name], old.pop((name, c.spec["index"]))))
        if len(cases[name]) % 128 == 0:
            print(name, len(cases[name]), flush=True)
    if old or {k: len(v) for k, v in cases.items()} != {k: base.SIZES[k] for k in base.WIDE}:
        raise ValueError("Roster changed")
    result = {"explain": dict(counts)}
    for name, rows in cases.items():
        result[name] = {"all": summarize(rows)}
        for b, label in ((True, "local"), (False, "other")):
            result[name][label] = summarize([r for r in rows if r["local"] == b])
    print("Solver", pp._solve.cache_info())
    detail = out / "cases.jsonl.gz"
    report = out / "study.json"
    data = b"".join(
        (json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n").encode()
        for v in cases.values()
        for r in v
    )
    text = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if verify:
        if gzip.decompress(detail.read_bytes()) != data or report.read_text() != text:
            raise ValueError("Schedule results changed")
    else:
        with detail.open("xb") as f:
            f.write(gzip.compress(data, mtime=0))
        with report.open("x") as f:
            f.write(text)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/plan-pilot"))
    cli.add_argument("--verify", action="store_true")
    arg = cli.parse_args()
    run(arg.root, arg.out, arg.verify)
