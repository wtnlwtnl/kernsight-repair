"""Construct wide, paired obligations and compare aggregate service costs."""

from __future__ import annotations

import argparse
import itertools
import json
import os
import random
from pathlib import Path
from statistics import median
from time import thread_time_ns

from kernsight.miss_counts import Crossing, Table


def patterns(rng, d, n, h, mixed):
    r = min((n - h + 2) // 2, d // 3)
    x = d // 2
    left = [1 << (i % r) for i in range(x)]
    b = ((1 << (h - 2)) - 1) << (2 * r)
    right = [b | (1 << (r + j % r)) for j in range(x)]
    if mixed:
        left[r:] = [rng.randrange(1, 1 << r) for _ in range(x - r)]
        right = [sum(1 << z for z in rng.sample(range(r, n), h - 1)) for _ in range(x)]
    return r, left + right


def service(bits, n, h):
    count = 0

    def pair(i, j):
        nonlocal count
        count += 1
        return (bits[i] | bits[j]).bit_count()

    half = len(bits) // 2
    t = Table(n, 0, tuple(x.bit_count() for x in bits), pair)
    return Crossing(t, h, tuple(range(half)), tuple(range(half, len(bits)))), lambda: count


def calculate(timed):
    rng = random.Random(818074)
    for d, (n, h), mixed in itertools.product(
        (16, 64, 256, 1024), ((13, 10), (26, 19), (52, 36)), (False, True)
    ):
        r, source = patterns(rng, d, n, h, mixed)
        for fault in (False, True):
            bits = source.copy()
            if fault:
                bits[-1] = (bits[-1] & (bits[-1] - 1)) | 1
            service_panel, reads = service(bits, n, h)
            start = reads()
            opts = service_panel.basis()
            calls = reads() - start
            if (
                opts.minimum != h - int(fault)
                or opts.rank != r
                or opts.calls != calls
                or calls != r * d - r * (r + 1) // 2
                or service_panel.direct() != opts.minimum
                or reads() != calls + service_panel.direct_calls
                or service_panel.interval != (h - 1, h)
            ):
                raise ArithmeticError("Different counts or unexpected time goal")
            row = {
                "n": n,
                "h": h,
                "width": d,
                "mixed": mixed,
                "fault": fault,
                "rank": r,
                "minimum": opts.minimum,
                "joint": calls,
                "direct": service_panel.direct_calls,
            }
            if timed:
                timings = {"direct": [], "basis": []}
                order = list(timings)
                if fault:
                    order.reverse()
                for _ in range(5):
                    for method in order:
                        f = getattr(service_panel, method)
                        t0 = thread_time_ns()
                        value = f()
                        elapsed = thread_time_ns() - t0
                        if value != (opts if method == "basis" else opts.minimum):
                            raise ArithmeticError("Inconsistent replay")
                        timings[method].append(elapsed)
                    order.reverse()
                row["ns"] = timings
            yield row


def summary(records):
    out = {}
    for r in records:
        times = r["ns"]
        if set(times) != {"direct", "basis"} or any(
            len(row) != 5 or any(type(t) is not int or t <= 0 for t in row)
            for row in times.values()
        ):
            raise ValueError("Invalid raw costs")
        a, b = [median(times[name]) for name in ("direct", "basis")]
        flat = max(0, b - a) / (r["direct"] - r["joint"]) if r["joint"] < r["direct"] else None
        out.setdefault(str(r["width"]), []).append(
            {
                "queries": [r["direct"], r["joint"]],
                "h": r["h"],
                "mixed": r["mixed"],
                "fault": r["fault"],
                "direct_ns": a,
                "basis_ns": b,
                "balance_ns": flat,
            }
        )
    return out


def run(out, verify):
    p = out / "scale.json"
    if verify:
        stored = json.loads(p.read_text())
        records = stored["records"]
        expect = list(calculate(False))
        if [{k: v for k, v in x.items() if k != "ns"} for x in records] != expect:
            raise ValueError("Different workload or counts")
        results = summary(records)
        if results != stored["summary"]:
            raise ValueError("Different recorded cost summary")
    else:
        cpus = sorted(os.sched_getaffinity(0))
        if len(cpus) != 1:
            raise ValueError("Pin the cost trial to one logical CPU")
        records = list(calculate(True))
        results = summary(records)
        out.mkdir(parents=True, exist_ok=True)
        with p.open("x") as fp:
            json.dump(
                {"cpus": cpus, "records": records, "summary": results}, fp, sort_keys=True, indent=2
            )
            fp.write("\n")
    for d, rows in results.items():
        print(
            d,
            len(rows),
            "trials",
            sum(r["direct_ns"] > r["basis_ns"] for r in rows),
            "basis faster",
            min(r["queries"][1] for r in rows),
            max(r["queries"][1] for r in rows),
            "requests",
        )


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--out", type=Path, default=Path("runs/counters"))
    args.add_argument("--verify", action="store_true")
    options = args.parse_args()
    run(options.out, options.verify)
