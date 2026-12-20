"""Compare stored counters against the entire accepted mapping at every mask."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from dataclasses import asdict
from itertools import combinations
from pathlib import Path

import balance_sql_study as sql
import question_study as questions
from deadline_reference import Reference

from kernsight import counters as ct
from kernsight import deadlines, minimal, miss_counts


def recount(source, arm, bp, mode):
    """Use direct rational comparisons and the independent histogram."""
    h = source.histogram(arm, bp)
    singles = []
    for j, cap in enumerate(source.plan.limits):
        num, den = cap.as_integer_ratio()
        t = h[1 << j]
        if mode == "separate":
            t = sum(
                r.valid[arm] and 15000 * den * r.elapsed[arm][j] <= (15000 - bp) * num
                for r in source.rows
            )
        singles.append(t)
    if mode == "pairs":
        singles.extend(h[(1 << i) | (1 << j)] for i, j in combinations(range(source.width), 2))
    return (h[0], *singles)


def decode(panel, source, k, bp):
    result = {}
    for mode in ct.FORMATS:
        c = ct.summarize(panel, mode, bp)
        observed = tuple(recount(source, a, bp, mode) for a in source.arms[1:])
        if observed != c.arms:
            raise ValueError("Aggregate counts differ from the raw clocks")
        first = ct.first_error(c, panel.rule, k)
        ok = True
        for mask, a in source.choices.items():
            needs_pair = a == panel.rule.default
            predicted = c.requires_both(mask, k)
            if not needs_pair and predicted:
                raise ValueError("Dropped a supported label")
            ok &= needs_pair == predicted
        if ok != (first > 0):
            raise ValueError("Force threshold failed at zero")
        # With all positive errors and upper ends the decoder covers its
        # largest region. Verify every mask on both sides of the transition.
        for inc in (max(0, first - 1), first):
            upper = ct.Summary(
                c.n, c.width, mode, tuple(tuple(min(c.n, x + inc) for x in row) for row in observed)
            )
            exact = all(
                upper.requires_both(mask, k, inc) == (a == panel.rule.default)
                for mask, a in source.choices.items()
            )
            if exact != (inc < first):
                raise ValueError("Different extremal error by enumeration")
        if 3 * k > 2 * panel.n:
            separation = ct.distances(panel.n, k, k)[mode]
        else:
            separation = 2 * k - panel.n if mode == "pairs" else 0
        if first * 2 < separation:
            raise ValueError("Separated regions confused prematurely")
        result[mode] = first
    return result


def check_counts(panel, reference, k, bp, expected):
    raw = miss_counts.prepare(panel, k, k, bp)
    record = {}
    if isinstance(raw, miss_counts.Decision):
        verdict = raw
    else:
        verdict = miss_counts.resolve(raw, k)
        extra = []
        for c in raw:
            out = c.basis()
            if c.direct() != out.minimum or not c.interval[0] <= out.minimum <= c.interval[1]:
                raise ArithmeticError("Rank procedure failed")
            extra.append({"bounds": list(c.interval), "direct": c.direct_calls, **asdict(out)})
        record["crossings"] = extra
    if verdict.passed != expected or reference.check(k, bp) != expected:
        raise ValueError("Different complete action decision")
    record.update(asdict(verdict))
    if expected:
        record["first"] = decode(panel, reference, k, bp)
    return record


def examine(plan, rows, guard, later):
    confirm = deadlines.Panel(plan, rows, guard)
    test = deadlines.Panel(plan, later, guard)
    ref1 = Reference(plan, rows, guard)
    ref2 = Reference(plan, later, guard)
    k = plan.design.k
    endpoint = confirm.level(k) - 1
    majority = len(later) // 2 + 1
    result = {"radius": endpoint, "panels": {}}
    for bp in sorted({0, 500, endpoint}):
        if bp < 0 or (bp > 0 and bp > endpoint):
            continue
        r = {"decision": check_counts(confirm, ref1, k, bp, endpoint >= 0)}
        if endpoint >= 0 and ref2.check(majority, bp):
            if not test.complete(majority, bp):
                raise ValueError("Different majority result")
            r["held"] = check_counts(test, ref2, majority, bp, True)
        result["panels"][str(bp)] = r
    return result


def archive_case(name, case):
    old = questions.audit(name, case)
    if case.active:
        plan = deadlines.plan(case.rows[:3], case.target, case.rank)
        if plan and plan.rule.default.bit_count() == 2:
            rows = [x.restrict(plan.arms) for x in case.fresh(plan.design.n)]
            old["audit"] = examine(plan, rows, case.guard, case.held)
    return old


def archives(root):
    with gzip.open(root / "questions/cases.jsonl.gz", "rt") as f:
        for old, row in zip(map(json.loads, f), questions.roster(root, archive_case), strict=True):
            data = row.pop("audit", None)
            if row != old:
                raise ValueError("Different roster")
            yield {"index": row["index"], "series": row["series"], "audit": data}


def controlled(root):
    folder = root / "balance-sql"
    with gzip.open(folder / "audit.jsonl.gz", "rt") as f:
        for i, (old, entry) in enumerate(
            zip(map(json.loads, f), sql.trial.stream(folder), strict=True)
        ):
            if old["spec"] != entry["spec"]:
                raise ValueError("SQL panel changed")
            for c, name in enumerate(sql.CLOCKS):
                result = {"index": i, "series": name, "audit": None}
                item = old[name]
                if item["timely"]:
                    _, p = sql.blockset(entry["log"], c)
                    rank = tuple(item["rank"])
                    target = minimal.Target(tuple(item["limits"]), rank[:2])
                    plan = deadlines.plan(p["pilot"], target, rank)
                    if plan and plan.rule.default.bit_count() == 2:
                        data = examine(plan, p["confirm"][: plan.design.n], sql.GUARDS, p["held"])
                        fixed = item["alternatives"]["boundary"]
                        if (
                            (data["radius"] >= 0) != fixed["issued"]
                            or ("held" in data["panels"]["0"]) != fixed["supported"]
                            or ("held" in data["panels"].get("500", {})) != fixed["kept_five"]
                            or max(-1, data["radius"])
                            != (fixed["radius"] if fixed["issued"] else -1)
                        ):
                            raise ValueError("Different SQL action")
                        result["audit"] = data
                yield result


def summarize(rows):
    result = {"roster": len(rows)}
    panels = [r["audit"] for r in rows if r["audit"]]
    result["pairs"] = len(panels)
    for scope in ("nominal", "five", "endpoint"):
        data = []
        for x in panels:
            key = {"nominal": "0", "five": "500", "endpoint": str(x["radius"])}[scope]
            if key in x["panels"]:
                data.append(x["panels"][key])
        s = result[scope] = {}
        for key in ("decision", "held"):
            raw = [x[key] for x in data if key in x]
            passed = [x for x in raw if x["passed"]]
            crossing = [x for x in raw if "crossings" in x]
            counts = [v for x in crossing for v in x["crossings"]]
            sub = s[key] = {
                "total": len(raw),
                "passed": len(passed),
                "status": dict(Counter(x["status"] for x in raw)),
                "crossing": len(crossing),
                "ambiguous_passed": sum(x["status"] == "ambiguous" for x in passed),
                "requested": sum(x["queries"] for x in raw),
                "compared": sum(x["direct"] for x in counts),
                "basis": sum(x["calls"] for x in counts),
                "ranks": dict(Counter(str(x["rank"]) for x in counts)),
            }
            for mode in ct.FORMATS:
                sub[mode] = [sum(x["first"][mode] > e for x in passed) for e in range(4)]
    return result


def run(root, out, verify, sql_only):
    groups = defaultdict(list)
    rows = list(controlled(root) if sql_only else archives(root))
    for row in rows:
        groups[row["series"]].append(row)
    summary = {"series": {k: summarize(r) for k, r in groups.items()}}
    if not sql_only:
        summary["all"] = summarize(rows)
    name = "sql" if sql_only else "archive"
    tab = out / f"{name}.json"
    detail = out / f"{name}.jsonl.gz"
    payload = "".join(
        json.dumps(x, sort_keys=True, separators=(",", ":")) + "\n" for x in rows
    ).encode()
    if verify:
        if (
            json.loads(tab.read_text()) != summary
            or gzip.decompress(detail.read_bytes()) != payload
        ):
            raise ValueError("Aggregate count replay changed")
    else:
        out.mkdir(parents=True, exist_ok=True)
        with tab.open("x") as f:
            json.dump(summary, f, indent=2, sort_keys=True)
            f.write("\n")
        with detail.open("xb") as f:
            f.write(gzip.compress(payload, mtime=0))
    for name, data in (summary["series"] if sql_only else {"all": summary["all"]}).items():
        for p, part in data["nominal"].items():
            print(name, p, part)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/counters"))
    cli.add_argument("--sql", action="store_true")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    run(args.root, args.out, args.verify, args.sql)
