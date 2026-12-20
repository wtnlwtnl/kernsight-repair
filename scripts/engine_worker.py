"""Collect a fixed set of lazy expressions under one installed version of Polars."""

from __future__ import annotations

import json
import sys
import time
from importlib.metadata import version
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kernsight import engine_inputs as data


def build(q, frame, right):
    a = pl.col("v1")
    b = pl.col("v2")
    c = pl.col("v3")
    if q == "G1":
        return frame.group_by("id1").agg(a.sum().alias("s"))
    if q == "G2":
        return frame.group_by("id1", "id2").agg(a.sum().alias("s"))
    if q == "G3":
        return frame.group_by("id3").agg(a.sum().alias("s"), c.mean().alias("m"))
    if q in ("G4", "G5"):
        x = frame.group_by("id4" if q == "G4" else "id6")
        return x.agg(
            *[
                (z.mean() if q == "G4" else z.sum()).alias(k)
                for k, z in zip(("a", "b", "c"), (a, b, c), strict=True)
            ]
        )
    if q == "G6":
        return frame.group_by("id4", "id5").agg(
            c.median().alias("median"), c.std(ddof=1).alias("sd")
        )
    if q == "G7":
        return frame.group_by("id3").agg((a.max() - b.min()).alias("gap"))
    if q == "G8":
        return (
            frame.drop_nulls("v3")
            .sort("v3", descending=True)
            .group_by("id6")
            .agg(c.head(2).alias("top"))
            .explode("top", empty_as_null=False)
        )
    if q == "G9":
        return frame.group_by("id2", "id4").agg((pl.corr(a, b) ** 2).alias("r2"))
    if q == "G10":
        return frame.group_by(*(f"id{i}" for i in range(1, 7))).agg(
            c.sum().alias("s"), a.count().alias("count")
        )
    key = {"J1": "id1", "J2": "id3", "J3": "id3", "J4": "text", "J5": "large"}[q]
    return frame.join(right[key], on=key, how="left" if q == "J3" else "inner").select(
        "rid", "v1", "lookup"
    )


def collect(query, pin):
    if pin:
        return query.collect(engine="in-memory")
    return query.collect()


def run(keys, size, token, order, timed):
    raw = data.generate(token, size, keys)
    columns = dict(raw.columns)
    if "text" in raw.dimensions:
        columns["text"] = raw.labels(columns["id3"])
    source = pl.DataFrame(columns).lazy()
    right = {}
    for key, values in raw.dimensions.items():
        if key == "text":
            values = {**values, key: raw.labels(values[key])}
        right[key] = pl.DataFrame(values).lazy()
    reports = [build(q, source, right) for q in keys]
    expected = [data.answer(raw, key) for key in keys]
    if (
        not order
        or len(set(order)) != len(order)
        or any(type(m) is not int or m < 0 or m >= 1 << len(keys) for m in order)
    ):
        raise ValueError("Invalid comparison")
    result = []
    observed = []
    for m in order:
        calls = []
        durations = []
        for j, query in enumerate(reports):
            pin = bool(m & (1 << j))
            if timed:
                start = time.perf_counter_ns()
                calls.append(collect(query, pin))
                durations.append(time.perf_counter_ns() - start)
            else:
                calls.append(collect(query, pin))
                durations.append(0)
        observed.append(calls)
        result.append(durations)
    # Hold outputs until all arms have executed. No validation in the timed loop.
    matches = [
        [
            exp.check(frame.columns, frame.to_numpy())
            for frame, exp in zip(frames, expected, strict=True)
        ]
        for frames in observed
    ]
    return result, matches


def main():
    print(
        json.dumps(
            {
                "polars": pl.__version__,
                "polars-runtime-32": version("polars-runtime-32"),
                "threads": pl.thread_pool_size(),
                "numpy": np.__version__,
                "python": list(sys.version_info[:3]),
            }
        ),
        flush=True,
    )
    for line in sys.stdin:
        times, valid = run(*json.loads(line))
        print(json.dumps([times, valid], separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
