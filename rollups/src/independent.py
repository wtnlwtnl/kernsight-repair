"""Independent recount from CSV and an optional second projection solver.

Deliberately no imports from the study code. The main audit uses only the
standard library. Use --milp for an independent integer program and bisection
check of every projected minimum. No GitHub or network access.
"""

import argparse
import csv
import gzip
import hashlib
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
from statistics import mean


def ensure(ok, why):
    if not ok:
        raise RuntimeError(why)


def csvrows(p):
    with p.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def first_increase(base, t):
    """Smallest flagged increase by inverting the two magnitude scales."""
    # A change has score at least 2 when either scale reaches 2
    # or both scales reach 1. These constants are fractions.
    boundary = max(0.0001, t, min(3 * t, 0.01, max(1.5 * t, 0.002)))
    n = int(base * boundary)

    def flagged(delta):
        r = delta / base
        return r >= max(t, 0.0001) and (
            r >= 3 * t or r * 100 >= 1 or (r >= 1.5 * t and r * 100 >= 0.2)
        )

    while flagged(n):
        n -= 1
    while not flagged(n + 1):
        n += 1
    return n + 1


def integer_minimum(columns, criteria):
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    n = len(columns)
    if n == 1:
        return 1
    matrix = np.array(columns, dtype=np.float64).T
    kwargs = dict(
        c=np.ones(n),
        integrality=np.ones(n),
        bounds=Bounds(np.zeros(n), np.ones(n)),
        constraints=[
            LinearConstraint(matrix, np.array(criteria), np.inf),
            LinearConstraint(np.ones((1, n)), 1, n - 1),
        ],
        options=dict(mip_rel_gap=0, time_limit=45),
    )
    ans = milp(**kwargs)
    if ans.status == 2:
        return n
    ensure(ans.success and ans.mip_gap <= 1.0e-8, f"undecided MILP {ans.message}")
    picks = [j for j, q in enumerate(ans.x) if q > 0.5]
    ensure(
        0 < len(picks) < n
        and all(sum(columns[j][i] for j in picks) >= d for i, d in enumerate(criteria)),
        "integer witness",
    )
    ensure(abs(ans.fun - len(picks)) < 1.0e-6, "fractional objective")
    return len(picks)


def check_projection(n, ids, dx, observed, cells, expected):
    checked = 0
    for label, keys in (
        ("all", dx),
        ("full", [k for k in dx if cells[k]["scenario"] == "full"]),
        ("incremental", [k for k in dx if cells[k]["scenario"].startswith("incr-")]),
        ("primary", [k for k in dx if cells[k]["category"] == "primary"]),
    ):
        if not keys:
            continue
        record = expected[n, label]
        ensure(int(record["d"]) == len(keys), "projection denominator")
        ref = [observed[n][k] for k in keys]
        costs = [[observed[m][k][1] - observed[m][k][0] for k in keys] for m in ids]
        limits = [first_increase(a, t) - 1 for a, _, _, t in ref]
        for anchor, y in [
            ("subtract", [b - a for a, b, _, _ in ref]),
            ("remain", list(map(sum, zip(*costs)))),
        ]:
            target = [value - cap for value, cap in zip(y, limits)]
            minimum = integer_minimum(costs, target)
            ensure(
                minimum == int(record[anchor + "_count"]),
                f"solver disagrees with {n} {label} {anchor}",
            )
            feasible = [
                m
                for m, r in zip(ids, costs)
                if all(x >= k for x, k in zip(r, target)) or len(ids) == 1
            ]
            ensure(feasible == record[anchor + "_singles"].split(), "singletons")
            checked += 1
    return checked


def review_tables(root):
    beta = root / "tries"
    for line in (beta / "SHA256SUMS").read_text().splitlines():
        h, n = line.split("  ")
        ensure(hashlib.sha256((beta / n).read_bytes()).hexdigest() == h, "review digest")
    labels = {
        (x["event"], x["member"]): x["overall"] in ("regression", "mixed")
        for x in csvrows(beta / "reports.csv")
        if x["selected"] == "1"
    }
    old = defaultdict(dict)
    for r in csvrows(beta / "measurements.csv"):
        p, q = int(r["base"]), int(r["value"])
        bar = first_increase(p, float(r["barrier"]))
        ensure((abs(q - p) >= bar) == (r["relevant"] == "1"), "prior relevance flag")
        old[r["event"], r["member"]][r["cell"]] = p, q - p, bar
    tables = defaultdict(list)
    for row in csvrows(root / "results/prior_bounds.csv"):
        tables[row["event"]].append(row)
    return labels, old, tables


def enumerate_prior(n, metadata, dx, panel, earlier):
    """Rebuild all 1--5 probe orders and enumerate every unknown bit per configuration."""
    labels, old, tables = earlier

    def priority(m):
        r = metadata[m]
        tier = 0 if int(r["compiler_rs"]) > 0 else 1 if int(r["library_rs"]) > 0 else 2
        return tier, -int(r["added"]) - int(r["deleted"]), int(r["position"])

    path = sorted(metadata, key=priority)
    weights = defaultdict(dict)
    for m in path:
        v = old[n, m]
        ensure(set(v) <= set(dx), "different configuration")
        weights["path"][m] = 0
        weights["aggregate"][m] = int(labels.get((n, m), False))
        weights["availability"][m] = int(bool(v))
        weights["overlap"][m] = sum(x >= limit for _, x, limit in v.values())
        weights["any"][m] = int(weights["overlap"][m] > 0)
        for bp in (10, 20, 50):
            weights["raw" + str(bp)][m] = sum(x * 10000 >= p * bp for p, x, _ in v.values())
    order = {k: sorted(path, key=lambda m, w=w: -w[m]) for k, w in weights.items()}
    ensure(len(tables[n]) == 40, "prior order budget count")
    for row in tables[n]:
        q = int(row["budget"])
        left = order[row["left"]][:q]
        right = order[row["right"]][:q]
        ensure(
            (left, right) == (row["left_set"].split(), row["right_set"].split()),
            "prior ordering changed",
        )
        a, b = set(left), set(right)
        lo = hi = 0
        if a != b:
            for k in dx:
                missing = []
                hit = set()
                for m in a | b:
                    if k not in panel[m] or panel[m][k][0] != panel[n][k][0]:
                        missing.append(m)
                    else:
                        p, z, y, _ = panel[m][k]
                        if y and z > p:
                            hit.add(m)
                possible = set()
                for i in range(1 << len(missing)):
                    actual = hit | {m for j, m in enumerate(missing) if i >> j & 1}
                    possible.add(int(bool(a & actual)) - int(bool(b & actual)))
                lo += min(possible)
                hi += max(possible)
        ensure((lo, hi) == (int(row["low"]), int(row["high"])), "prior contrast bounds")
    return len(tables[n])


def audit(root, use_solver):
    data = root / "archive"
    out = root / "results"
    for line in (data / "SHA256SUMS").read_text().splitlines():
        h, name = line.split("  ")
        ensure(hashlib.sha256((data / name).read_bytes()).hexdigest() == h, "archive digest")
    events = {r["event"]: r for r in csvrows(data / "events.csv")}
    members = defaultdict(dict)
    for r in csvrows(data / "members.csv"):
        members[r["event"]][r["member"]] = r
    cells = {r["cell"]: r for r in csvrows(data / "cells.csv")}
    sources = {(r["event"], r["variant"]): r for r in csvrows(data / "comparisons.csv")}
    published = {r["event"]: r for r in csvrows(out / "signals.csv") if r["domain"] == "exact"}
    stops = {(r["event"], r["policy"]): r for r in csvrows(out / "stop.csv")}
    proposed = (
        {(r["event"], r["scope"]): r for r in csvrows(out / "projection.csv")} if use_solver else {}
    )
    earlier = review_tables(root)
    totals = Counter()
    gains = []
    seen = set()
    with gzip.open(data / "instructions.csv.gz", "rt", encoding="ascii", newline="") as f:
        records = csv.reader(f)
        next(records)
        for n, rows in groupby(records, lambda x: x[0]):
            panel = defaultdict(dict)
            count = Counter()
            for _, m, k, a, b, flag, t in rows:
                count[m] += 1
                src = sources[n, m]
                if src["status"] != "ok" or cells[k]["target"] != "x86_64-unknown-linux-gnu":
                    continue
                if n in events:
                    target = events[n] if m == n else members[n][m]
                    ensure(
                        src["base"] == events[n]["base"]
                        and src["version"] == target["version"]
                        and m == src["service_pr"]
                        and src["contiguous"] == "1",
                        "join failure",
                    )
                ensure(k not in panel[m], "duplicate")
                a, b = int(a), int(b)
                threshold = first_increase(a, float(t))
                ensure((abs(b - a) >= threshold) == (flag == "1"), "inverted threshold")
                panel[m][k] = (a, b, flag == "1", float(t))
            for m, v in count.items():
                ensure(int(sources[n, m]["n_cells"]) == v, "service row count")
            totals["rows"] += sum(count.values())
            if n not in events:
                continue
            seen.add(n)
            ids = list(members[n])
            ensure(len(ids) == int(events[n]["size"]), "roster")
            totals["members"] += len(ids)
            dx = [k for k, (a, b, flag, t) in panel[n].items() if b > a and flag]
            if not dx:
                continue
            totals["with_flags"] += 1
            totals["review_bounds"] += enumerate_prior(n, members[n], dx, panel, earlier)
            if not all(k in panel[m] and panel[m][k][0] == panel[n][k][0] for k in dx for m in ids):
                ensure(n not in published, "incomplete event included")
                continue
            totals["complete"] += 1
            match = {
                m: {k for k in dx if panel[m][k][2] and panel[m][k][1] > panel[m][k][0]} for m in ids
            }
            union = set.union(*match.values())
            best = max(map(len, match.values()))
            extra = len(union) - best
            raw = [len(dx), best, len(union), extra, len(dx) - len(union)]
            ensure(
                raw == [int(published[n][k]) for k in ("d", "best", "union", "gain", "unmatched")],
                "event agreement",
            )
            totals["positive"] += int(extra > 0)
            totals["d"] += len(dx)
            totals["union"] += len(union)
            totals["best"] += best
            gains.append(extra / len(dx))
            for policy in ("roster", "churn", "path"):

                def key(m, policy=policy, meta=members[n]):
                    row = meta[m]
                    tier = 0 if int(row["compiler_rs"]) else 1 if int(row["library_rs"]) else 2
                    churn = int(row["added"]) + int(row["deleted"])
                    return (
                        tier if policy == "path" else 0,
                        -churn if policy != "roster" else 0,
                        int(row["position"]),
                    )

                order = sorted(ids, key=key)
                j = next((i for i, m in enumerate(order) if match[m]), len(order) - 1)
                for rule in ("first", "one_more", "tier"):
                    if rule == "tier" and policy != "path":
                        continue
                    limit = j
                    if rule == "one_more" and len(match[order[j]]) < len(dx):
                        limit = min(j + 1, len(ids) - 1)
                    if rule == "tier":
                        x = set(match[order[j]])
                        while (
                            limit + 1 < len(ids)
                            and len(x) < len(dx)
                            and key(order[j])[0] == key(order[limit + 1])[0]
                        ):
                            limit += 1
                            x.update(match[order[limit]])
                    actual = set.union(*(match[m] for m in order[: limit + 1]))
                    ref = stops[n, policy + "_" + rule]
                    ensure(
                        (int(ref["matched"]), int(ref["queries"])) == (len(actual), limit + 1),
                        "stop rule",
                    )
                    totals["decisions"] += 1
            if use_solver:
                totals["milps"] += check_projection(n, ids, dx, panel, cells, proposed)
    ensure(set(events) == seen and totals["complete"] == len(published), "population check")
    if use_solver:
        ensure(totals["milps"] == 2 * len(proposed), "incomplete MILP audit")
    print(
        "Verified", len(events), "merges", dict(totals), "event-mean gain", format(mean(gains), ".8f")
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument("--milp", action="store_true")
    args = p.parse_args()
    audit(args.root, args.milp)
