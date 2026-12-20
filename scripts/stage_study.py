"""Crossed and widened pilot schedules on frozen dense measurements.

Polars is explicitly assessment-only. Never use unexecuted methods to
replace the result of an actual invocation. See docs/stage-pilot.md.
"""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import balance_sql_study as sql
import catalog_trial
import path_trial
import policy_study as ps
import question_study as q
from deadline_reference import Reference

from kernsight import deadlines as dd
from kernsight import policy_controls as pc
from kernsight import stage_pilot as sp

SIZES = {
    "discovery": 336,
    "original": 336,
    "one": 336,
    "duck": 56,
    "separate": 120,
    "linked": 120,
    "direct": 256,
    "joined": 256,
    "paths": 960,
    "balance": 168,
    "control": 28,
    "engine": 455,
}
WIDE = {"direct": 5, "joined": 5, "paths": 4}


def roster(root):
    for name in ("discovery", "original", "one", "duck", "engine"):
        for c in ps.recordings(root, name):
            if c.group == ("primary" if name == "engine" else "standard"):
                yield name, c
    yield from q.native(root, lambda name, c: (name, c))
    yield from database_cases(root)
    yield from calibration_cases(root)


def database_cases(root):
    for s, _, guard, (alarm, _, rows, held) in catalog_trial.stream(root / "catalog"):
        if s["sham"]:
            continue
        active = alarm.alarm is not None and alarm.alarm >= s["change"]
        rank = alarm.orders["plan"][:5] if active else ()
        yield s["mode"], ps.Case(s, s["mode"], active, alarm.limits, rank, rows, guard, held)
    for s, _, _, guard, (chart, _, rows, held, _) in path_trial.stream(root / "paths"):
        if s["hot"] or s["sham"]:
            continue
        t = chart.first("aligned")
        active = t is not None and t >= s["change"]
        rank = chart.propose(t, s["edit"]).orders["plan"][:4] if active else ()
        yield "paths", ps.Case(s, "paths", active, chart.limits, rank, rows, guard, held)


def calibration_cases(root):
    path = root / "balance-sql"
    with gzip.open(path / "audit.jsonl.gz", "rt") as f:
        for item, audit in zip(sql.trial.stream(path), map(json.loads, f), strict=True):
            s = item["spec"]
            if audit["spec"] != s:
                raise ValueError("Different profile")
            _, p = sql.blockset(item["log"], 0)
            x = audit["wall"]
            if x["timely"] != bool(x["rank"]):
                raise ValueError("Unexpected eligibility")
            name = "control" if s["control"] else "balance"
            yield (
                name,
                ps.Case(
                    s,
                    name,
                    x["timely"],
                    x["limits"],
                    tuple(x["rank"]),
                    p["pilot"] + p["confirm"],
                    sql.GUARDS,
                    p["held"],
                ),
            )


def prior(c, rows, rank, choice):
    before = dd.plan(rows, c.target, rank)
    planned = pc.proposals(rows, c.target, rank, allow_open=False)
    if bool(before) != bool(choice) or bool(planned) != bool(choice):
        raise ValueError("Different original proposal")
    if choice:
        if (
            choice.rule.rule != before.rule
            or choice.rule.design != before.design
            or choice.rule.cost != before.cost
        ):
            raise ValueError("Different original rule or cost")
        for key, m in (
            ("boundary", choice.rule),
            ("fixed", choice.fixed),
            ("switch", choice.switch),
        ):
            if tuple(m.rule.lookup(j) for j in range(1 << m.rule.width)) != planned[key]:
                raise ValueError("Changed comparison")


def recover(plan, rows, guard, k, held=False):
    """Independent integer enumeration at each evaluated radius."""
    check = Reference(plan, rows, guard)
    if plan.job_only:
        a = plan.rule.default
        result = bool(check.clean[a] and min(check.facts(a, 0, 0)) >= k)
        if not held and result != bool(plan.confirm_job(rows, guard)):
            raise ValueError("Wrong job-only confirmation")
        return int(result) - 1
    if held:
        panel = dd.Panel(plan, rows, guard)
        level = panel.level(k)
    else:
        level = plan.confirm(rows, guard).level
    for radius in (0, 500):
        if check.check(k, radius) != (level >= radius + 1):
            raise ValueError("Different independent decision")
    return level


def outcome(plan, c, diagnostic):
    record = {
        "cost": plan.screening if diagnostic else plan.cost,
        "target": plan.rule.default,
        "cases": [list(v) for v in plan.rule.cases],
        "cross": bool(plan.rule.cases and not plan.rule.single_gate),
        "guard": all(c.guard[a] for a in plan.rule.outputs),
    }
    if not diagnostic:
        fresh = [t.restrict(plan.arms) for t in c.fresh(plan.design.n)]
        record["confirm"] = recover(plan, fresh, c.guard, plan.design.k)
    held = [t.restrict(plan.arms) for t in c.held]
    record["held"] = recover(plan, held, c.guard, len(held) // 2 + 1, True)
    return record


def trials(name):
    for variant in ("raw", "pool", "rotate", "repeat"):
        yield 3, variant, False
    if name in WIDE:
        yield 3, "raw", True
        for job in (False, True):
            for p in range(3 + int(not job), WIDE[name] + 1):
                yield p, "pool", job
            if WIDE[name] == 5:
                yield 5, "once", job
            if job:
                for v in ("rotate", "repeat"):
                    yield 3, v, True


def test_unit(name, c):
    diagnostic = name == "engine"
    active = bool(c.active)
    record = {
        "series": name,
        "index": c.spec["index"],
        "eligible": active,
        "rank": list(c.rank) if active else [],
        "methods": {},
    }
    cache = {}
    if active:
        if len(c.rank) < WIDE.get(name, 3):
            raise ValueError("Insufficient ranked candidates")
        record["invalid"] = any(
            not all(r.restrict(v).valid.values())
            for r, v in zip(c.rows[:3], sp.schedule(c.rank[:3]), strict=True)
        )
    for p, variant, job in trials(name):
        call = 0
        choice = None
        if active:
            rank = tuple(c.rank[:p])
            views = sp.schedule(rank, once=variant == "once")
            selected = [r.restrict(v) for r, v in zip(c.rows[:3], views, strict=True)]
            call = sum(len(t.order) for t in selected)
            choice = sp.choose(selected, c.target, rank, variant, job=job)
            if variant == "raw" and not job:
                prior(c, selected, rank, choice)
        key = ("job/" if job else "") + variant + str(p)
        rules = (
            ("rule",)
            if job or variant in ("rotate", "repeat", "once")
            else ("rule", "fixed", "switch")
        )
        for kind in rules:
            result = {"cost": call}
            if choice:
                plan = getattr(choice, kind)
                k = (plan.rule, job, plan.cost)
                if k not in cache:
                    cache[k] = outcome(plan, c, diagnostic)
                result = cache[k]
            record["methods"][key + ("." + kind if kind != "rule" else "")] = result
    return record


def indicators(row, key):
    job = key.startswith("job/")
    diagnostic = row["series"] == "engine"
    m = row["methods"][key]
    start = 0 if job else 1
    kept = m.get("held", -1) >= start
    vote = m.get("confirm", -1) >= start
    success = kept and (diagnostic or vote)
    return {
        "nominated": "target" in m,
        "guard_failure": not m.get("guard", True),
        "calls": m["cost"],
        "assessment": kept,
        **({} if diagnostic else {"issued": vote, "unsupported": vote and not kept}),
        "supported": success,
        **(
            {}
            if job
            else {
                "cross": success and m.get("cross", False),
                "variable": success and bool(m.get("cases")),
                "at500": m.get("held", -1) >= 501 and (diagnostic or m.get("confirm", -1) >= 501),
            }
        ),
    }


def summarize(rows):
    names = list(rows[0]["methods"])
    totals = {}
    pairs = {}
    for key in names:
        metrics = Counter()
        for row in rows:
            metrics.update(indicators(row, key))
        totals[key] = dict(metrics)
        suffix = key.split(".", 1)[1:]
        raw = (
            ("job/" if key.startswith("job/") else "")
            + "raw3"
            + ("." + suffix[0] if suffix else "")
        )
        pool = raw.replace("raw", "pool")
        for base in (raw, pool, key + ".fixed", key + ".switch"):
            if base == key or base not in names:
                continue
            gain = []
            loss = []
            different = changed = 0
            for row in rows:
                a, b = (row["methods"][k] for k in (key, base))
                changed += a.get("target") != b.get("target")
                different += (a.get("target"), a.get("cases")) != (b.get("target"), b.get("cases"))
                ours, theirs = (indicators(row, k)["supported"] for k in (key, base))
                if ours != theirs:
                    (gain if ours else loss).append(row["index"])
            pairs[key + " vs " + base] = {
                "different": different,
                "anchor": changed,
                "gain": gain,
                "loss": loss,
            }
    return {
        "units": len(rows),
        "eligible": sum(r["eligible"] for r in rows),
        "invalid": sum(r.get("invalid", False) for r in rows),
        "methods": totals,
        "comparisons": pairs,
    }


def check(row, original):
    if row["series"] not in {"control", "balance", "engine"}:
        source = "catalog" if row["series"] in ("joined", "direct") else row["series"]
        old = original[(source, row["index"])]
        u = indicators(row, "raw3")
        if old["complete"] != u["issued"] or old["supported"] != u["supported"]:
            raise ValueError("Unmodified decision changed")


def run(root, out, verify):
    with gzip.open(root / "questions/cases.jsonl.gz", "rt") as f:
        old = {(r["series"], r["index"]): r for r in map(json.loads, f)}
    series = defaultdict(list)
    for name, c in roster(root):
        r = test_unit(name, c)
        check(r, old)
        series[name].append(r)
        if len(series[name]) == SIZES[name]:
            print(name, len(series[name]), flush=True)
    if {k: len(v) for k, v in series.items()} != SIZES:
        raise ValueError("Wrong denominators")
    if any(len({r["index"] for r in v}) != len(v) for v in series.values()):
        raise ValueError("Repeated input")
    summaries = {k: summarize(v) for k, v in series.items()}
    output = out / "cases.jsonl.gz"
    report = out / "study.json"
    data = b"".join(
        (json.dumps(r, separators=(",", ":"), sort_keys=True) + "\n").encode()
        for v in series.values()
        for r in v
    )
    if verify:
        if (
            json.loads(report.read_text()) != summaries
            or gzip.decompress(output.read_bytes()) != data
        ):
            raise ValueError("Changed pilot study")
    else:
        out.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as f:
            f.write(gzip.compress(data, mtime=0))
        with report.open("x") as f:
            json.dump(summaries, f, indent=2, sort_keys=True)
            f.write("\n")
    print("Checked", sum(SIZES.values()), "units with separate Polars diagnostic")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/stage-pilot"))
    cli.add_argument("--verify", action="store_true")
    arg = cli.parse_args()
    run(arg.root, arg.out, arg.verify)
