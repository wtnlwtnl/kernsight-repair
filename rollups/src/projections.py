"""Stress-test two extrapolations for unmeasured subsets, never observed backouts."""

from __future__ import annotations

import argparse
from pathlib import Path

from records import ARCHIVE, ROOT, Reader, check, service_flag
from score import write


def cap(a, barrier):
    """Largest positive integer displacement a probe could have without a flag."""
    lo = 0
    hi = 1
    while not service_flag(a, a + hi, barrier):
        hi *= 2
    while lo + 1 < hi:
        q = (lo + hi) // 2
        if service_flag(a, a + q, barrier):
            hi = q
        else:
            lo = q
    return lo


def minimum(effects, demand):
    """Smallest nonempty certified-by-model subset, with full removal as fallback.

    For each configuration we need the sum of selected columns to reach
    demand. A per-configuration sum of the largest remaining positive effects
    bounds what k additional choices can do even for signed effects.
    """
    n = len(effects)
    check(n > 0 and demand and all(len(x) == len(demand) for x in effects), "empty decision table")
    singles = [i for i, v in enumerate(effects) if all(x >= y for x, y in zip(v, demand))]
    if singles or n == 1:
        return 1, singles or [0]
    best = n
    if n == 2:
        return best, []
    # With no feasible singleton, a row with no positive entry cannot be
    # essential to a minimum proper solution of size >=2.
    order = [i for i in range(n) if max(effects[i]) > 0]
    order.sort(key=lambda i: -sum(x >= y for x, y in zip(effects[i], demand) if x > 0))
    m = len(order)
    if m < 2:
        return best, []
    vec = [effects[i] for i in order]
    d = len(demand)
    upper = [None] * m
    for pos in range(m):
        limit = m - pos
        accum = [[0] * d for _ in range(limit + 1)]
        for j in range(d):
            values = sorted((max(0, r[j]) for r in vec[pos:]), reverse=True)
            c = 0
            for k, v in enumerate(values, 1):
                c += v
                accum[k][j] = c
        upper[pos] = accum

    def search(pos, need, count):
        nonlocal best
        if count >= best:
            return
        if count and max(need) <= 0:
            best = count
            return
        left = min(best - 1 - count, m - pos)
        if left < 1 or any(x > v for x, v in zip(need, upper[pos][left])):
            return
        search(pos + 1, [x - y for x, y in zip(need, vec[pos])], count + 1)
        search(pos + 1, need, count)

    search(0, demand, 0)
    return best, []


def evaluate(e, keys, name):
    n = len(e.meta)
    effects = [[e.data[i][k].b - e.data[i][k].a for k in keys] for i in range(n)]
    totals = list(map(sum, zip(*effects)))
    actual = [e.whole[k].b - e.whole[k].a for k in keys]
    threshold = [cap(e.whole[k].a, e.whole[k].barrier) for k in keys]
    hits, unknown = e.bits(keys)
    check(not any(unknown) and all(x > v for x, v in zip(actual, threshold)), "observed alert")
    leader = max(range(n), key=lambda i: hits[i].bit_count())
    record = dict(
        event=e.pr,
        n=n,
        scope=name,
        d=len(keys),
        best=e.meta[leader].number,
        best_hits=hits[leader].bit_count(),
        empty_sum_missed=sum(x <= c for x, c in zip(totals, threshold)),
        full_subtract_left=sum(a - x > c for a, x, c in zip(actual, totals, threshold)),
    )
    for label, anchor in [("subtract", actual), ("remain", totals)]:
        need = [x - c for x, c in zip(anchor, threshold)]
        smallest, single = minimum(effects, need)
        record[label + "_count"] = smallest
        record[label + "_best"] = int(leader in single)
        record[label + "_singles"] = " ".join(str(e.meta[i].number) for i in single)
    return record


def projections(reader):
    for e in reader.cohort():
        keys = e.flags()
        if not keys or len(e.common(keys)) != len(keys):
            continue
        for label, subset in [
            ("all", keys),
            ("primary", e.flags(primary=True)),
            ("full", [k for k in keys if e.cells[k]["scenario"] == "full"]),
            ("incremental", [k for k in keys if e.cells[k]["scenario"].startswith("incr-")]),
        ]:
            if subset:
                yield evaluate(e, subset, label)


def summarize(result):
    full = {r["event"]: r for r in result if r["scope"] == "all"}
    for mode in ("all", "primary", "full", "incremental"):
        group = [r for r in result if r["scope"] == mode]
        row = dict(scope=mode, n=len(group), d=sum(r["d"] for r in group))
        for field in ("empty_sum_missed", "full_subtract_left"):
            row[field + "_keys"] = sum(r[field] for r in group)
            row[field + "_events"] = sum(r[field] > 0 for r in group)
        for label in ("subtract", "remain"):
            field = label + "_count"
            row[label + "_one"] = sum(r[field] == 1 for r in group)
            row[label + "_leader"] = sum(r[label + "_best"] for r in group)
            row[label + "_vs_all"] = sum(r[field] != full[r["event"]][field] for r in group)
        row["changed_leader"] = sum(r["best"] != full[r["event"]]["best"] for r in group)
        row["different"] = sum(r["subtract_count"] != r["remain_count"] for r in group)
        row["one_disagrees"] = sum(
            (r["subtract_count"] == 1) != (r["remain_count"] == 1) for r in group
        )
        yield row


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ARCHIVE)
    p.add_argument("--output", type=Path, default=ROOT / "results")
    args = p.parse_args()
    result = list(projections(Reader(args.input)))
    write(args.output / "projection.csv", result)
    write(args.output / "projection_summary.csv", list(summarize(result)))
    for label in ("all", "primary", "full", "incremental"):
        sub = [r for r in result if r["scope"] == label]
        print(
            label,
            len(sub),
            "different minimum sizes",
            sum(r["subtract_count"] != r["remain_count"] for r in sub),
        )
