"""Frozen execution switch and timing stability across new pytest sessions."""

from __future__ import annotations

import argparse
import itertools
import json
from collections import Counter, defaultdict
from math import comb
from pathlib import Path
from statistics import median

import downstream_trial as trial

from kernsight import component_rules as rules
from kernsight import necessity as ns

POLICIES = {
    "switch": ns.Policy(2, 3, ((1, 1),)),
    "P": ns.Policy(2, 1, ()),
    "PV": ns.Policy(2, 3, ()),
}
K = {"confirm": 93, "assess": 81}
ARMS = trial.rt.ARMS


def threshold(n):
    """Allocate 0.025 to each complete hypothesis."""
    return next(i for i in range(n + 1) if 40 * sum(comb(n, j) for j in range(i, n + 1)) <= 2**n)


def original(project):
    # Warm medians of integer ns times 1.5 lie on the quarter nanosecond grid.
    return tuple(round(t * 4_000_000) / 4 for t in project["limits_ms"])


def changed_limits(prior):
    if len(prior) != trial.PRIOR or any(x is None for x in prior):
        return None
    return tuple(1.5 * median(t[j] for t in prior) for j in (0, 1))


def contrast(rows, limits, guards, k):
    """A known invalid subset supplies neither kind of vote, an invalid recommendation vetoes."""
    t = {a: rules.votes(rows, limits, a) for a in (1, 2, 3)}
    hits = {ARMS[a]: [len(t[a].hit_rows(m)) for m in range(4)] for a in t}
    misses = {ARMS[a]: [len(t[a].miss_rows(m)) for m in range(4)] for a in (1, 2)}
    results = {}
    for key, policy in POLICIES.items():
        mask = [policy.choose(m) for m in range(4)]
        counts = [list(rules.obligations(t, a, m)) for m, a in enumerate(mask)]
        passed = [
            t[a].valid and guards[a] and min(ns_) >= k for a, ns_ in zip(mask, counts, strict=True)
        ]
        if all(passed) != (ns.violation(policy, t, k, k, guards) is None):
            raise ValueError("Mismatch between boundary and direct checks")
        results[key] = {
            "assignment": mask,
            "votes": counts,
            "passed": passed,
            "complete": all(passed),
        }
    return {
        "limits_ns": list(limits),
        "hits": hits,
        "misses": misses,
        "policies": results,
        "lost": len(t[1].hit_rows(0) - t[1].hit_rows(2)),
        "gained": len(t[1].hit_rows(2) - t[1].hit_rows(0)),
    }


def prepare(blocks):
    if sorted(blocks) != list(range(trial.N)) or any(set(b) != set(ARMS) for b in blocks.values()):
        raise ValueError("Missing or extra paired observations")
    if any(not item[0] for b in blocks.values() for item in b.values()):
        return None
    if any(not b["installed"][1] for b in blocks.values()):
        return None
    return [
        rules.Row(i, {j: b[a][2] if b[a][1] else None for j, a in enumerate(ARMS)})
        for i, b in sorted(blocks.items())
    ]


def trend(rows, limits):
    parts = []
    for start in range(0, len(rows), 40):
        batch = rows[start : start + 40]
        hits = {}
        typical = {}
        for i, a in enumerate(ARMS):
            times = [sum(r.variants[i]) for r in batch if r.variants[i] is not None]
            typical[a] = median(times) if times else None
            if i:
                t = rules.votes(batch, limits, i)
                hits[a] = [len(t.hit_rows(m)) for m in range(4)]
        parts.append({"offset": start, "median_ns": typical, "hits": hits})
    return parts


def serial(rows):
    loads = [sum(r.variants[0]) for r in rows]
    center = sum(loads) / len(loads)
    den = sum((x - center) ** 2 for x in loads)
    if den == 0:
        return None
    return round(sum((x - center) * (y - center) for x, y in itertools.pairwise(loads)) / den, 6)


def phase(values, phase, limits, guards):
    previous = []
    blocks = defaultdict(dict)
    effects = Counter()
    failures = Counter()
    for row, ok in values:
        _, kind, i, _, arm = row["spec"]
        r = row["result"]
        if not ok:
            failures[arm] += 1
        has = trial.old.duration(r)
        d = tuple(r["ns"][:2]) if has else None
        if kind == "baseline":
            previous.append(d if ok else None)
        else:
            if arm in blocks[i]:
                raise ValueError("Repeated invocation")
            blocks[i][arm] = (has, ok, d)
        if row["before"] is not None and row["after"] is not None:
            diff = {k: v - row["before"][k] for k, v in row["after"].items()}
            if min(diff.values()) >= 0:
                effects.update(diff)
                effects["covered_launches"] += 1

    rows = prepare(blocks)
    recalibrated = changed_limits(previous)
    doc = {
        "failures": dict(failures),
        "invalid_panel": rows is None,
        "throttle": dict(effects),
        "fresh_limits_ns": None if recalibrated is None else list(recalibrated),
    }
    if rows is None:
        return doc
    k = K[phase]
    return {
        **doc,
        "k": k,
        "n": len(rows),
        "chunks": trend(rows, limits),
        "lag_one": serial(rows),
        "frozen": contrast(rows, limits, guards, k),
        "refit": None if recalibrated is None else contrast(rows, recalibrated, guards, k),
    }


def study(out, fedora, live, refresh):
    old, _, expected = trial.panel(fedora, live, refresh)
    guards = {i: old["checks"][a] for i, a in enumerate(ARMS)}
    if threshold(trial.N) != K["confirm"] or K["assess"] != trial.N // 2 + 1:
        raise ValueError("Incorrect critical count")
    by = defaultdict(list)
    expense = 0
    for r, ok in trial.archived(out, fedora, expected):
        label, _, _, name, _ = r["spec"]
        by[name, label].append((r, ok))
        expense += r["result"]["elapsed"]
    output = {}
    for name in trial.PACKAGES:
        limits = original(old["projects"][name])
        panels = {p: phase(by[name, p], p, limits, guards) for p in trial.PHASES}
        complete = {}
        for setting in ("frozen", "refit"):
            complete[setting] = {
                key: all(
                    v.get(setting) is not None and v[setting]["policies"][key]["complete"]
                    for v in panels.values()
                )
                for key in POLICIES
            }
        output[name] = {"phases": panels, "both": complete, "primary": complete["frozen"]["switch"]}
    return {"packages": output, "launches": sum(map(len, by.values())), "elapsed_ns": expense}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/downstream"))
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    result = study(args.out, args.root / "fedora", args.root / "live", args.root / "refresh")
    file = args.out / "study.json"
    if args.verify:
        if result != json.loads(file.read_text()):
            raise ValueError("Different downstream outcomes")
    else:
        file.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(result["launches"], {k: v["both"] for k, v in result["packages"].items()})


if __name__ == "__main__":
    main()
