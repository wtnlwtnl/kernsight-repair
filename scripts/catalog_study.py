"""Audit live and independent dense decisions on 100 fresh requests per SQLite deployment."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import catalog_trial as ct

from kernsight import forecast, pilot, ranges, simultaneous
from kernsight import range_dispatch as live

THRESHOLD = 501
METHODS = ("live", "plan", "time", "static", "order", "split2", "all2", "all3", "first")


def replay(rows, order, target, guard):
    """Use the same fresh horizon, with a separate recorded four-input verdict per arm."""
    size = 26 if len(order) == 3 else 17
    pick = pilot.nominate(rows[:3], target, order, rule="separate")
    if not pick.mask:
        return live.Result(0, -1, "no_nominee", pick.executions, pick.executions)
    trial = ranges.Trial(pick, size)
    for row in rows[3:]:
        if not trial.needed:
            break
        trial.add(row.restrict(trial.needed))
    end = trial.result()
    full = ranges.dense(trial.geometry, pick.mask, rows[3 : 3 + trial.design.n], trial.design.k)
    if end.level != full:
        raise ValueError("Inconsistent sparse result")
    if not end.confirmed:
        reason = "invalid_output" if end.veto else "insufficient"
    else:
        reason = "retained" if guard[pick.mask] else "behavior"
    return live.Result(pick.mask, end.level, reason, end.cost, end.full_cost)


def whole(rows, rank, target, guard):
    plan = simultaneous.design(len(rank))
    chosen = simultaneous.decide(rows[: plan.n], target, rank)
    if not chosen.mask:
        return live.Result(0, -1, "insufficient", chosen.executions, chosen.executions)
    score = ranges.dense(ranges.Geometry.from_target(target), chosen.mask, rows[: plan.n], plan.k)
    if score < 0:
        raise ValueError("Point acceptance did not extend to the anchored target")
    return live.Result(
        chosen.mask,
        score,
        "retained" if guard[chosen.mask] else "behavior",
        chosen.executions,
        chosen.executions,
    )


def single(rows, rank, target, guard):
    pick = forecast.direct_choice(1 << rank[0], target, rank)
    trial = ranges.Trial(pick, len(rows))
    for row in rows:
        if not trial.needed:
            break
        trial.add(row.restrict(trial.needed))
    answer = trial.result()
    status = (
        "insufficient" if not answer.confirmed else "retained" if guard[pick.mask] else "behavior"
    )
    return live.Result(pick.mask, answer.level, status, answer.cost, answer.full_cost)


def decisions(active, alarm, reply, shadow, guard):
    if not active:
        return dict.fromkeys(METHODS, live.Result(0, -1, "no_alarm", 0, 0))
    if len(shadow) != 29 or len({b.token for b in shadow}) != 29 or not reply:
        raise ValueError("Missing dense request or sparse transcript")
    out = {"live": reply}
    for key, rank in alarm.orders.items():
        out[key] = replay(shadow, rank[:3], alarm.target, guard)
    rank = alarm.orders["plan"]
    out["split2"] = replay(shadow, rank[:2], alarm.target, guard)
    for d in (2, 3):
        out[f"all{d}"] = whole(shadow, rank[:d], alarm.target, guard)
    out["first"] = single(shadow, rank, alarm.target, guard)
    if set(out) != set(METHODS) or any(
        y.cost > y.full_cost or y.full_cost > 80 for y in out.values()
    ):
        raise ValueError("Unbudgeted comparator")
    return out


@dataclass(frozen=True)
class Assessment:
    valid: bool
    hits: int
    timely: bool
    level: int
    excessive: bool


def reference(rows, target, guard):
    if len(rows) not in (20, 100) or len({x.token for x in rows}) != len(rows):
        raise ValueError("Use the first 20 or all 100 assessment requests")
    geom = ranges.Geometry.from_target(target)
    k = len(rows) // 2 + 1
    initial = {}
    negatives = {}
    for m in ct.FULL[1:]:
        valid = guard[m] and all(x.valid[m] for x in rows)
        values = [geom.score(x.elapsed[0], x.elapsed[m]) for x in rows]
        yes = [a if row.valid[m] else -1 for row, (a, _, _) in zip(rows, values, strict=True)]
        no = [b if row.valid[m] else -1 for row, (_, b, _) in zip(rows, values, strict=True)]
        hits = sum(y >= 0 for y in yes)
        if any(
            (u >= 0) != bool(r.valid[m] and target.timely(r.elapsed[0], r.elapsed[m]))
            for u, r in zip(yes, rows, strict=True)
        ):
            raise ValueError("Different anchor semantics")
        initial[m] = (valid, hits, valid and hits >= k, ranges.kth(yes, k) if valid else -1)
        negatives[m] = ranges.kth(no, k)
    result = {}
    for m, (ok, hits, timely, upper) in initial.items():
        strict = [x for x in ct.FULL[1:] if x != m and x & m == x]
        excess = timely and any(initial[x][2] for x in strict)
        level = min([upper, *(negatives[x] for x in strict)]) if m != 255 else -1
        if level >= 0 and (not timely or excess):
            raise ValueError("Contradictory positive certificate")
        result[m] = Assessment(ok, hits, timely, level, excess)
    return result


def classify(a, t):
    if not a.retained:
        return "abstain"
    value = t[a.retained]
    if not value.valid:
        return "invalid"
    if not value.timely:
        return "late"
    return "overreach" if value.excessive else "minimal"


def outcomes(spec, doc, guard, parts):
    alarm, action, rows, held = parts
    active = alarm.alarm is not None and alarm.alarm >= spec["change"]
    offers = decisions(active, alarm, action, rows, guard)
    if {b.token for b in rows}.intersection(b.token for b in held):
        raise ValueError("Assessment is not independent")
    first = reference(held[:20], alarm.target, guard)
    later = reference(held, alarm.target, guard)
    possible = {m for m in ct.FULL[1:-1] if later[m].timely}
    any_box = any(later[m].level >= THRESHOLD for m in possible)
    unit = {
        "index": spec["index"],
        "mode": spec["mode"],
        "sham": spec["sham"],
        "old": spec["old"],
        "removed": (0 if spec["sham"] else int(spec["old"]).bit_count()),
        "alarm": active,
        "early": alarm.alarm is not None and not active,
        "delay": alarm.alarm - spec["change"] if active else -1,
        "opportunity": bool(possible),
        "with_alarm": active and bool(possible),
        "opportunity5": any_box,
        "whole": later[255].timely,
        "dominated": later[255].excessive,
        "live_calls": sum(len(r[1]) for _, r in doc["live"]),
        "shadow_calls": len(rows) * (len(ct.FULL) - 1),
        "held_calls": len(held) * len(ct.FULL),
        "monitor_calls": 3 + len(doc["trace"]),
    }
    for name, order in alarm.orders.items():
        top = pilot.family(order[:3])
        unit["covered_" + name] = active and bool(possible.intersection(top))
        unit["hit_" + name] = active and (1 << order[0]) in possible
        unit["contains5_" + name] = active and any(later[m].level >= THRESHOLD for m in top)
    for name in METHODS:
        a = offers[name]
        kept = a.retained
        status = classify(a, later)
        short = classify(a, first)
        five = bool(kept and a.level >= THRESHOLD)
        yield {
            **unit,
            "method": name,
            "nominee": a.nominee,
            "arm": kept,
            "statement": a.level,
            "status": a.reason,
            "cost": a.cost,
            "complete_cost": a.full_cost,
            "kept": bool(kept),
            "changed_size": kept.bit_count(),
            "status20": short,
            "status100": status,
            **{k: status == k for k in ("minimal", "overreach", "late", "invalid")},
            "minimal20": short == "minimal",
            "changed_assessment": short != status,
            "positive": bool(kept and later[kept].level >= 0),
            "five": five,
            "supported5": five and later[kept].level >= THRESHOLD,
            "claimed": bool(kept and later[kept].level >= a.level),
            "claimed20": bool(kept and first[kept].level >= a.level),
            "unsupported5": five and later[kept].level < THRESHOLD,
            "only_restored_indexes": bool(kept and not spec["sham"] and kept & ~spec["old"] == 0),
        }


def answer(rows):
    fields = (
        "cost",
        "complete_cost",
        "kept",
        "minimal",
        "overreach",
        "late",
        "invalid",
        "minimal20",
        "changed_assessment",
        "positive",
        "five",
        "supported5",
        "claimed",
        "claimed20",
        "unsupported5",
        "only_restored_indexes",
    )
    metrics = {k: sum(x[k] for x in rows) for k in fields}
    if metrics["kept"] != sum(metrics[k] for k in ("minimal", "overreach", "late", "invalid")):
        raise ValueError("Missing outcome")
    return {"n": len(rows), **metrics, "status": dict(Counter(r["status"] for r in rows))}


def paired(a, b):
    if [x["index"] for x in a] != [x["index"] for x in b]:
        raise ValueError("Incomplete matching")
    out = {}
    for key in ("kept", "minimal", "five", "supported5", "claimed"):
        out[key] = [
            sum((x[key], y[key]) == (i, j) for x, y in zip(a, b, strict=True))
            for i, j in ((1, 1), (1, 0), (0, 1), (0, 0))
        ]
    out["different_arms"] = sum(x["arm"] != y["arm"] for x, y in zip(a, b, strict=True))
    return out


def summarize(rows):
    table = {name: [r for r in rows if r["method"] == name] for name in METHODS}
    base = table["live"]
    fields = (
        "alarm",
        "early",
        "opportunity",
        "opportunity5",
        "with_alarm",
        "whole",
        "dominated",
        "live_calls",
        "shadow_calls",
        "held_calls",
        "monitor_calls",
        *(
            f"{metric}_{rank}"
            for metric in ("covered", "hit", "contains5")
            for rank in ("plan", "time", "static", "order")
        ),
    )
    return {
        "n": len(base),
        "trace": {k: sum(x[k] for x in base) for k in fields},
        "delay": dict(Counter(str(x["delay"]) for x in base)),
        "decisions": {name: answer(v) for name, v in table.items()},
        "paired_plan": {
            name: paired(table["plan"], table[name]) for name in METHODS if name != "plan"
        },
    }


def study(root):
    rows = []
    for spec, doc, guard, measurements in ct.stream(root):
        rows.extend(outcomes(spec, doc, guard, measurements))
    if len(rows) != ct.COUNT * len(METHODS):
        raise ValueError("Incomplete deployment set")
    main = [x for x in rows if not x["sham"]]
    control = [x for x in rows if x["sham"]]
    doc = {
        "primary": summarize(main),
        "control": summarize(control),
        "mode": {m: summarize([x for x in main if x["mode"] == m]) for m in ct.db.SQL},
        "removed": {str(k): summarize([x for x in main if x["removed"] == k]) for k in range(9)},
    }
    return doc, rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/catalog"))
    cli.add_argument("--decisions", type=Path)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    doc, rows = study(args.out)
    dest = args.out / "study.json"
    if args.verify:
        if json.loads(dest.read_text()) != doc:
            raise ValueError("Different decisions or held outcomes")
    else:
        with dest.open("x") as f:
            json.dump(doc, f, allow_nan=False, indent=2)
            f.write("\n")
    if args.decisions:
        with args.decisions.open("x") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(doc["primary"]["trace"])
    for key, v in doc["primary"]["decisions"].items():
        print(
            key,
            *[v[k] for k in ("kept", "minimal", "overreach", "late", "five", "supported5", "cost")],
        )
    print("control", doc["control"]["decisions"]["live"])


if __name__ == "__main__":
    main()
