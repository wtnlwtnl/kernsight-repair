"""Evaluate confirmed SQL interventions on a new set of 128 matched jobs per bundle."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import duck_trial as dt

from kernsight import pilot, queries, ranges
from kernsight import service_levels as sl

LEVELS = (50, 90, 95)
METHODS = {
    "live": 90,
    "unequal90": 90,
    "balanced90": 90,
    "unequal95": 95,
    "balanced95": 95,
    "majority": 50,
}
ALTERNATIVES = {"all": 7, "previous": 8, "patch": 9}
FIVE = 501
VERDICTS = ("invalid", "late", "tie", "excess", "miss_tie", "unresolved", "minimal")


def replay(rows, target, rank, panel, q, *, balanced=False):
    """Compare on one common pool. Never peek at the assessment requests."""
    start = pilot.PILOT if q == 50 else sl.PILOT
    if q == 50:
        pick = pilot.nominate(rows[:start], target, rank, rule="separate")
    else:
        pick = sl.nominate(rows[:start], target, rank)
    if not pick.mask:
        return sl.resolve(pick, None, False)
    if q == 50:
        trial = ranges.Trial(pick, 26)
        pool = rows[start : start + trial.design.n]
        full = ranges.dense(trial.geometry, pick.mask, pool, trial.design.k)
    else:
        trial = sl.Trial(pick, q, balanced=balanced)
        pool = rows[start : start + trial.plan.n[0]]
        full = trial.dense(pool)
    for row in pool:
        if not trial.needed:
            break
        trial.add(row.restrict(trial.needed))
    result = trial.result()
    if result.level != full:
        raise ValueError("Different dense and sparse decisions on the same observations")
    failures = tuple(r.token for r in panel if not r.valid[pick.mask]) if full >= 0 else ()
    return sl.resolve(pick, result, full >= 0, failures)


def compare(live, rows, target, rank, panel):
    if live is None:
        if rows:
            raise ValueError("No operational trial but shadow observations")
        return dict.fromkeys(METHODS, sl.Decision(0, -1, 0, 0, "no_alarm"))
    if len(rows) != 61:
        raise ValueError("Incomplete shadow trial")
    policies = {"live": live}
    for name, q in METHODS.items():
        if name != "live":
            policies[name] = replay(
                rows, target, rank, panel, q, balanced=name.startswith("balanced")
            )
    if len({x.mask for name, x in policies.items() if name not in ("majority", "live")}) != 1:
        raise ValueError("Unequal and balanced allocations saw different pilots")
    for name, decision in policies.items():
        if not decision.cost <= decision.full <= (160 if METHODS[name] == 95 else 80):
            raise ValueError("Unbudgeted policy")
    return policies


@dataclass(frozen=True)
class Arm:
    valid: bool
    hits: int
    misses: int
    hit_score: int
    miss_score: int
    tie: bool
    miss_tie: bool

    @property
    def timely(self):
        return self.valid and self.hit_score >= 0


class Reference:
    def __init__(self, rows, panel, target):
        if (
            len(rows) != 128
            or len(panel) != 4
            or len({b.token for b in [*rows, *panel]}) != 132
            or any(set(r.order) != set(dt.ALL) for r in [*rows, *panel])
        ):
            raise ValueError("Assessment needs 128 matched requests and four boundary probes")
        self.n = len(rows)
        self.hits = {}
        self.misses = {}
        self.valid = {}
        geom = ranges.Geometry.from_target(target)
        for m in dt.ALL[1:]:
            hit_scores = []
            miss_scores = []
            ok = all(r.valid[m] for r in panel)
            for r in rows:
                a, b = r.elapsed[0], r.elapsed[m]
                h, f, _ = geom.score(a, b)
                hit = target.timely(a, b)
                if (h >= 0) != hit or (f >= 0) == hit:
                    raise ValueError("Incorrect boundaries for a job-only anchor")
                ok &= r.valid[m]
                hit_scores.append(h if r.valid[m] else -1)
                miss_scores.append(f if r.valid[m] else -1)
            self.hits[m] = sorted(hit_scores, reverse=True)
            self.misses[m] = sorted(miss_scores, reverse=True)
            self.valid[m] = ok

    def at(self, q):
        sl.probability(q)
        a, b = self.n * q, self.n * (100 - q)
        out = {}
        for m in self.hits:
            passed = sum(x >= 0 for x in self.hits[m])
            failed = sum(x >= 0 for x in self.misses[m])
            if passed + failed > self.n or self.valid[m] and passed + failed != self.n:
                raise ValueError("Invalid evidence counts")
            out[m] = Arm(
                self.valid[m],
                passed,
                failed,
                self.hits[m][a // 100],
                self.misses[m][b // 100],
                passed * 100 == a,
                failed * 100 == b,
            )
        return out


def assess(mask, ref):
    if mask == 0:
        return "abstain", -1
    if mask not in range(1, 8):
        raise ValueError("Only forward edits have explicit subsets")
    a = ref[mask]
    if not a.valid:
        return "invalid", -1
    if not a.timely:
        return ("tie" if a.tie else "late"), -1
    subs = [ref[s] for s in pilot.subsets(mask) if s != mask]
    if any(x.timely for x in subs):
        return "excess", -1
    level = min([a.hit_score, *(x.miss_score for x in subs)])
    if level < 0:
        return ("miss_tie" if any(x.miss_tie for x in subs) else "unresolved"), -1
    return "minimal", level


def outcomes(spec, doc, parsed):
    t, rank, target, live, shadow, panel, held = parsed
    plans = compare(live, shadow, target, rank, panel)
    active = t is not None and t >= spec["change"]
    if active != (live is not None):
        raise ValueError("Action without timely notification")
    ref = Reference(held, panel, target)
    data = {q: ref.at(q) for q in LEVELS}
    base = {
        "index": spec["index"],
        "jobs": "+".join(spec["keys"]),
        "sham": spec["sham"],
        "early": t is not None and not active,
        "alarm": active,
        "delay": t - spec["change"] if active else -1,
        "rank": "".join(str(i) for i in rank) if active else "",
        "warm_and_trace": 3 + len(doc["times"]),
        "actual_calls": sum(len(r[1]) for r in doc["live"]),
        "shadow_calls": len(shadow) * 7,
        "panel_calls": len(panel) * 10,
        "held_calls": len(held) * 10,
        "mismatches": len(doc["mismatch"]),
    }
    for q, axes in data.items():
        possible = {m for m in range(1, 7) if axes[m].timely}
        robust = {m for m in possible if assess(m, axes)[1] >= FIVE}
        base[f"opportunity{q}"] = bool(possible)
        base[f"opportunity5pt_{q}"] = bool(robust)
        base[f"with_alarm{q}"] = active and bool(possible)
        base[f"first{q}"] = active and (1 << rank[0]) in possible
        base[f"covered2_{q}"] = active and bool(possible.intersection(pilot.family(rank[:2])))
        for key, m in ALTERNATIVES.items():
            base[f"{key}{q}"] = axes[m].timely
        base[f"all_excess{q}"] = assess(7, axes)[0] == "excess"
    for name, p in plans.items():
        m = p.retained
        stats = {
            "policy": name,
            "q": METHODS[name],
            "reason": p.reason,
            "pick": p.mask,
            "selected_pair": p.mask.bit_count() == 2,
            "arm": m,
            "statement": p.level,
            "kept": bool(m),
            "pair": m.bit_count() == 2,
            "cost": p.cost,
            "complete_cost": p.full,
            "held_hits": data[90][m].hits if m else -1,
        }
        for q, axes in data.items():
            status, level = assess(m, axes)
            stats[f"held{q}"] = status
            stats[f"score{q}"] = level
            stats[f"supported{q}"] = bool(m and level >= p.level)
        at = METHODS[name]
        stats["claimed5"] = bool(m and p.level >= FIVE)
        stats["supported5"] = stats["claimed5"] and stats[f"score{at}"] >= FIVE
        for key in ALTERNATIVES:
            stats[f"only_forward_{key}"] = (
                stats[f"held{at}"] == "minimal" and not base[f"{key}{at}"]
            )
        yield {**base, **stats}


def summary(rows):
    a = rows[0]
    out = {
        k: sum(r[k] for r in rows)
        for k in (
            "cost",
            "complete_cost",
            "selected_pair",
            "kept",
            "pair",
            "claimed5",
            "supported5",
            *(f"only_forward_{key}" for key in ALTERNATIVES),
        )
    }
    out["reason"] = dict(Counter(r["reason"] for r in rows))
    for q in LEVELS:
        c = Counter(r[f"held{q}"] for r in rows)
        if sum(c[k] for k in VERDICTS) != out["kept"]:
            raise ValueError("Did not assess every accepted arm")
        out[f"held{q}"] = {k: c[k] for k in ("abstain", *VERDICTS)}
        out[f"pairs{q}"] = sum(r["pair"] and r[f"held{q}"] == "minimal" for r in rows)
    out["entire_range"] = sum(r[f"supported{a['q']}"] for r in rows)
    return out


def pairs(left, right):
    if [r["index"] for r in left] != [r["index"] for r in right]:
        raise ValueError("Mismatched bundles")
    out = {}
    for q in LEVELS:
        out[f"minimal{q}"] = [
            sum(
                (x[f"held{q}"] == "minimal", y[f"held{q}"] == "minimal") == (i, j)
                for x, y in zip(left, right, strict=True)
            )
            for i, j in ((1, 1), (1, 0), (0, 1), (0, 0))
        ]
    out["different"] = sum(x["arm"] != y["arm"] for x, y in zip(left, right, strict=True))
    return out


def summarize(rows):
    table = {name: [x for x in rows if x["policy"] == name] for name in METHODS}
    a = table["live"]
    columns = (
        "alarm",
        "early",
        "warm_and_trace",
        "actual_calls",
        "shadow_calls",
        "panel_calls",
        "held_calls",
        "mismatches",
        *(
            f"{metric}{q}"
            for q in LEVELS
            for metric in (
                "opportunity",
                "opportunity5pt_",
                "with_alarm",
                "first",
                "covered2_",
                *ALTERNATIVES,
                "all_excess",
            )
        ),
    )
    trace = {k: sum(r[k] for r in a) for k in columns}
    return {
        "n": len(a),
        "trace": trace,
        "delay": dict(Counter(str(r["delay"]) for r in a)),
        "decisions": {name: summary(group) for name, group in table.items()},
        "paired": {
            f"{x}-{y}": pairs(table[x], table[y])
            for x, y in [
                ("live", "unequal90"),
                ("unequal90", "balanced90"),
                ("unequal90", "majority"),
                ("unequal95", "balanced95"),
                ("unequal95", "majority"),
                ("unequal90", "unequal95"),
            ]
        },
    }


def operation_summary(values):
    """Every unit is a matched input. Time an edit with the other two queries unchanged."""
    ref, current, patch, edit = zip(*values, strict=True)

    def compare_to(a, b):
        return {
            "median_ratio": median(x / y for x, y in zip(a, b, strict=True)),
            "faster": sum(x < y for x, y in zip(a, b, strict=True)),
            "saves_gt20": sum(5 * x < 4 * y for x, y in zip(a, b, strict=True)),
        }

    return {
        "n": len(values),
        "ns": dict(
            zip(
                ("previous", "current", "patch", "edit"),
                map(median, (ref, current, patch, edit)),
                strict=True,
            )
        ),
        "current_vs_previous": compare_to(current, ref),
        "patch_vs_current": compare_to(patch, current),
        "edit_vs_current": compare_to(edit, current),
        "edit_vs_previous": compare_to(edit, ref),
    }


def study(root):
    rows = []
    by_op = defaultdict(list)
    by_arm = defaultdict(list)
    for s, doc, parsed in dt.stream(root):
        rows.extend(outcomes(s, doc, parsed))
        if s["sham"]:
            continue
        held = parsed[-1]
        for i, key in enumerate(s["keys"]):
            for r in held:
                by_op[key].append(tuple(r.elapsed[m][i] for m in (8, 0, 9, 1 << i)))
        for r in held:
            for m in r.order:
                by_arm[str(m)].append(sum(r.elapsed[m]))
    if len(rows) != dt.COUNT * len(METHODS) or any(len(by_op[k]) != 21 * 128 for k in queries.TAGS):
        raise ValueError("Incomplete engine transition or job combinations")
    doc = {
        "primary": summarize([x for x in rows if not x["sham"]]),
        "control": summarize([x for x in rows if x["sham"]]),
        "operations": {k: operation_summary(by_op[k]) for k in queries.TAGS},
        "ns": {m: median(times) for m, times in sorted(by_arm.items())},
    }
    return doc, rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/duck"))
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--decisions", type=Path)
    args = cli.parse_args()
    report, rows = study(args.out)
    path = args.out / "study.json"
    if args.verify:
        if json.loads(path.read_text()) != report:
            raise ValueError("Different DuckDB conclusions")
    else:
        with path.open("x") as f:
            json.dump(report, f, indent=2, allow_nan=False)
            f.write("\n")
    if args.decisions:
        with args.decisions.open("x") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    for case in ("primary", "control"):
        group = report[case]
        print(case, group["n"], group["trace"])
        for method, stats in group["decisions"].items():
            print(
                method,
                stats["kept"],
                stats["pair"],
                stats["cost"],
                stats["held90"],
                stats["entire_range"],
            )


if __name__ == "__main__":
    main()
