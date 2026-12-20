"""Audit actual adaptive requests against all deadline choices, including hidden cells."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import median

import physical_trial as pt
from grouping_study import paired_test


def bounds(name, observations, choices, limits, guard, level):
    """Prove the stated level with no skipped votes. Rule out the next with all skipped votes.

    Uses raw durations, actual observations and the explicit eight choices.
    No references to pruning state, compressed boundaries, or their slack calculation.
    """
    mask = choices[-1]
    n, k = (200, 101) if name == "held" else ((13, 10) if mask.bit_count() == 2 else (26, 18))
    if len(observations) > n:
        raise ValueError("Unexpected extra observation")
    measured = Counter()
    valid = defaultdict(list)
    for _, arms, times, changes in observations:
        base = sum(times[arms.index(0)])
        for a, elapsed, delta in zip(arms, times, changes, strict=True):
            measured[a] += 1
            if not any(delta):
                valid[a].append((base, elapsed))

    def within(ns, cap, r):
        top, bottom = cap.as_integer_ratio()
        return 15000 * ns * bottom <= top * (15000 - r)

    @lru_cache(maxsize=48)
    def hit_counts(a, r):
        table = [0] * 8
        for base, elapsed in valid[a]:
            if sum(elapsed) * 10000 >= (8000 - r) * base or not within(
                sum(elapsed), sum(limits), r
            ):
                continue
            late = sum(1 << j for j in range(3) if not within(elapsed[j], limits[j], r))
            for j in range(8):
                if j & late == 0:
                    table[j] += 1
        return table

    def supports(at, optimistic):
        if at < 0:
            return True
        for j in range(8) if at else [7]:
            a = choices[j]
            if (
                not guard[a]
                or len(valid[a]) != measured[a]
                or (not optimistic and measured[a] != n)
            ):
                return False
            radius = max(0, at - 1)
            hits = hit_counts(a, radius)[j]
            if hits + (n - measured[a] if optimistic else 0) < k:
                return False
            for sub in range(1, a):
                if sub & a != sub:
                    continue
                misses = len(valid[sub]) - hit_counts(sub, -radius)[j]
                if misses + (n - measured[sub] if optimistic else 0) < k:
                    return False
        return True

    if not -1 <= level <= 2001 or not supports(level, False):
        raise ValueError("A retained assertion uses missing or invalid evidence")
    if level < 2001 and supports(level + 1, True):
        raise ValueError("A larger assertion remains feasible on the observed cells")


def audit(record):
    spec = record["case"]
    decision = record["decision"]
    phases = defaultdict(list)
    for phase, block in record["log"]:
        phases[phase].append(block)
    counts = {k: sum(len(b[1]) for b in group) for k, group in phases.items()}
    outcome = {
        "index": spec["index"],
        "group": spec["group"],
        "ops": spec["ops"],
        "timely": decision["timely"],
        "silent": decision["alarm"] is None,
        "mask": decision.get("mask", 0),
        "counts": counts,
        "invalid": {
            tag: sum(any(d) for obs in table for d in obs[3]) for tag, table in phases.items()
        },
    }
    if not outcome["mask"]:
        if set(counts) - {"pilot", "warm", "prior", "current"}:
            raise ValueError("Extra data without a proposal")
        return outcome
    guard = dict.fromkeys(range(8), True)
    for _, order, _, changes in phases["edge"]:
        for a, delta in zip(order, changes, strict=True):
            guard[a] &= not any(delta)
    for name, report in decision["reports"].items():
        claims = report["choices"]
        level, held = report["level"], record["held"][name]
        if report["calls"] != counts[name] + counts["pilot"] or counts["pilot"] != 21:
            raise ValueError("Disputed number of executions")
        all_ok = dict.fromkeys(guard, True)
        bounds(name, phases[name], claims, decision["limits"], all_ok, report["before_guards"])
        bounds(name, phases[name], claims, decision["limits"], guard, level)
        bounds("held", phases["held"], claims, decision["limits"], guard, held)
        outcome[name] = {
            **report,
            "held": held,
            "position": spec["periods"].index(name) + 1,
            "ns": record["ns"][name],
            "work_ns": sum(sum(t) for b in phases[name] for t in b[2]),
            "anchor": level >= 0,
            "complete": level >= 1,
            "support": level >= 1 and held >= 1,
            "five": level >= 501 and held >= 501,
            "endpoint": level >= 1 and held >= level,
            "changed": len(set(claims)) > 1,
        }
    return outcome


def total(rows, name):
    selected = [row[name] for row in rows if name in row]
    keys = ("anchor", "complete", "support", "five", "endpoint", "changed", "pruned")
    total = {k: sum(row[k] for row in selected) for k in keys}
    paid = sum(row["counts"].get("pilot", 0) for row in rows if not row["mask"])
    total.update(
        pruned=total["pruned"] + paid,
        voters=len(selected),
        calls=paid + sum(row["calls"] for row in selected),
        wall_ns=sum(row["ns"] for row in selected),
        work_ns=sum(row["work_ns"] for row in selected),
        supported_changed=sum(row["changed"] and row["support"] for row in selected),
        nominees_lost=sum(row["before_guards"] > row["level"] for row in selected),
        by_position=dict(Counter(row["position"] for row in selected)),
    )
    return total


def difference(left, right):
    if len(left) != len(right):
        raise ValueError("Unmatched procedures")
    c = Counter(zip(left, right, strict=True))
    return {
        "left_only": c[True, False],
        "right_only": c[False, True],
        "both": c[True, True],
        "neither": c[False, False],
    }


def comparison(rows, name):
    left = [bool(row.get("rule", {}).get("support")) for row in rows]
    right = [bool(row.get(name, {}).get("support")) for row in rows]
    selected = [row for row in rows if row["mask"]]
    same = [r for r in selected if r[name]["choices"] == r["rule"]["choices"]]
    discord = sum(r[name]["support"] != r["rule"]["support"] for r in same)
    relative = [r["rule"]["ns"] / r[name]["ns"] for r in selected]
    return {
        **difference(left, right),
        "same": len(same),
        "discord_same": discord,
        "median_ratio": median(relative) if relative else None,
    }


def summarize(rows, previous):
    answer = {}
    for group in pt.original.GROUPS:
        cases = [r for r in rows if r["group"] == group]
        if len(cases) != (120 if group == "mixed" else 20):
            raise ValueError("Incomplete randomized cohort")
        old = [previous[r["index"]] for r in cases]
        current = [r.get("rule", {}).get("support", False) for r in cases]
        report = {
            "n": len(cases),
            "timely": sum(r["timely"] for r in cases),
            "silent": sum(r["silent"] for r in cases),
            "picks": sum(bool(r["mask"]) for r in cases),
            "pairs": sum(r["mask"].bit_count() == 2 for r in cases),
            "invalid": dict(sum((Counter(r["invalid"]) for r in cases), Counter())),
            "checks": sum(r["counts"].get("edge", 0) for r in cases),
            "assessment": sum(r["counts"].get("held", 0) for r in cases),
            "methods": {p: total(cases, p) for p in pt.PERIODS},
            "rule_vs": {p: comparison(cases, p) for p in pt.PERIODS if p != "rule"},
            "new_vs_old_rule": difference(current, old),
        }
        if group == "mixed":
            c = report["rule_vs"]["fixed"]
            report["primary"] = paired_test(c["left_only"], c["right_only"])
            report["omit"] = {}
            for i, op in enumerate(pt.rt.TARGETS):
                rest = [r for r in cases if i not in r["ops"]]
                report["omit"][op] = {
                    k: sum(bool(r.get(k, {}).get("support")) for r in rest)
                    for k in ("fixed", "switch", "rule")
                }
        answer[group] = report
    return answer


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/physical"))
    cli.add_argument("--imaging", type=Path, default=Path("results/imaging"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    with gzip.open(args.imaging / "decisions.json.gz", "rt") as f:
        earlier = {
            d["index"]: d["regular"]["structure"].get("held", False)
            for d in json.load(f)
            if d["tolerance"] == 0 and d["mode"] == "linked"
        }
    if len(earlier) != 180:
        raise ValueError("Missing preceding series")
    rows = [audit(r) for r in pt.stream(args.out)]
    summary = json.loads(json.dumps(summarize(rows, earlier), allow_nan=False))
    path = args.out / "study.json"
    detail = args.out / "audit.jsonl.gz"
    if args.verify:
        with gzip.open(detail, "rt") as f:
            if [json.loads(line) for line in f] != rows or json.loads(path.read_text()) != summary:
                raise ValueError("Physical aggregate changed")
    else:
        if path.exists() or detail.exists():
            raise FileExistsError("Existing physical analysis")
        pt.original.save(detail, rows)
        path.write_text(json.dumps(summary, indent=2) + "\n")
    c = summary["mixed"]
    print(c["primary"])
    for k, v in c["methods"].items():
        print(k, v["complete"], v["support"], v["calls"], v["endpoint"])


if __name__ == "__main__":
    main()
