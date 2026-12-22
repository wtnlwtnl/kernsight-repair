"""Cost response and accounting for compiler functions on the #163111 size intervention."""

from __future__ import annotations

import argparse
import gzip
import json
import re
from collections import Counter
from functools import lru_cache
from itertools import product
from pathlib import Path
from statistics import median

from blob_inputs import (
    EMPTY,
    HERE,
    ORIGINAL,
    ROLES,
    SETTINGS,
    UNIT,
    hashes,
    original,
    schedule,
)
from records import ROOT, check
from score import write

FORMS = ("binary", "text", "both", "fixed")
VERSIONS = tuple(r for r in ROLES if r != "p")
GRID = tuple(k for k in SETTINGS if k != "utf8")


def expected(setting, model):
    b, t, _ = SETTINGS[setting]
    return {"binary": b * UNIT // 8, "text": t * UNIT // 8, "both": (b + t) * UNIT // 16, "fixed": 0}[
        model
    ]


def vector(positive, negative):
    return tuple(sorted({x - y for x in positive for y in negative}))


def contrast(data, role, name):
    left = data[role, name]
    right = data["p", name]
    return median(left) - median(right), vector(left, right)


def difference(data, role, name, base):
    effect, options = contrast(data, role, name)
    if name == base:
        return 0, (0,)
    ref, refs = contrast(data, role, base)
    return effect - ref, vector(options, refs)


def residuals(data, role, model, grid=GRID):
    """Sharp range of worst errors. One empty-input comparison is shared."""
    inputs = [k for k in grid if k != EMPTY]
    check(inputs and EMPTY in grid and len(set(grid)) == len(grid), "grid")
    preds = {k: expected(k, model) for k in inputs}
    median_errors = {k: abs(difference(data, role, k, EMPTY)[0] - preds[k]) for k in inputs}
    best = []
    worst = []
    for ref in contrast(data, role, EMPTY)[1]:
        # Conditional on ref, every other cell can be set independently.
        possible = [[abs(v - ref - preds[k]) for v in contrast(data, role, k)[1]] for k in inputs]
        best.append(max(map(min, possible)))
        worst.append(max(map(max, possible)))
    key = max(inputs, key=median_errors.get)
    return dict(
        role=role,
        model=model,
        max_error=median_errors[key],
        where=key,
        min_possible=min(best),
        max_possible=max(worst),
    )


@lru_cache(maxsize=32768)
def normalize(fn):
    """Merge labels differing only by rustc hex disambiguators for descriptive accounting."""
    fn = re.sub(r"::h[a-f0-9]{16}(?=$|\.)", "", fn)
    fn = re.sub(r"\[[a-f0-9]{8,16}\](?=::)", "", fn)
    return fn


def funcs(raw, column):
    counts = Counter()
    for symbol, values in raw.items():
        counts[normalize(symbol)] += values[column]
    return counts


def append_samples(doc, previous, role, order, settings, data, sources, instructions):
    """Keep one trace per median process so all of its named functions still sum to the total."""
    runs = doc["runs"]
    raw = doc["counts"]
    check([(x["repeat"], x["name"]) for x in runs] == list(order), "input order")
    check(
        raw
        and all(
            k and len(v) == len(runs) and all(type(y) is int and y >= 0 for y in v)
            for k, v in raw.items()
        ),
        "trace columns",
    )
    for i, r in enumerate(runs):
        check(
            r["instructions"] > 0
            and sum(v[i] for v in raw.values()) == r["instructions"]
            and re.fullmatch(r"[0-9a-f]{64}", r["trace"])
            and r["started"] <= r["finished"]
            and (not i or runs[i - 1]["finished"] <= r["started"]),
            "profile",
        )
    for name, (b, t, kind) in settings.items():
        ids = [i for i, x in enumerate(runs) if x["name"] == name]
        costs = [runs[i]["instructions"] for i in ids]
        check(len(costs) == 3, "triplicate")
        data[role, name] = costs
        representative = ids[costs.index(median(costs))]
        symbols = funcs(raw, representative)
        check(sum(symbols.values()) == median(costs), "command with median total")
        sources[role, name] = symbols
        instructions.append(
            dict(
                role=role,
                setting=name,
                binary_mib=b,
                text_mib=t,
                encoding=kind,
                low=min(costs),
                mid=median(costs),
                high=max(costs),
                selected_repeat=runs[representative]["repeat"],
                labels=len(symbols),
                previous=median([x["instructions"] for x in previous["runs"]])
                if name == ORIGINAL
                else "",
            )
        )


def audit(directory):
    check(
        {p.name for p in directory.glob("*.json.gz")} == {role + ".json.gz" for role in ROLES},
        "incomplete size tests",
    )
    input_hashes = hashes()
    data = {}
    sources = {}
    instructions = []
    previous_pos = 0
    identity = (
        "compiler",
        "archives",
        "valgrind",
        "cargo",
        "controls",
        "tool",
        "cargo_args",
        "argv",
        "source",
    )
    cores = set()
    for role in ROLES:
        previous = original(role)
        doc = json.loads(gzip.decompress((directory / (role + ".json.gz")).read_bytes()))
        check(
            doc["role"] == role
            and doc["hashes"] == input_hashes
            and all(doc[k] == previous[k] for k in identity),
            "build, source or command",
        )
        check(previous["position"] > previous_pos, "reference order")
        previous_pos = previous["position"]
        check(len(doc["cpu"]) == 1 and type(doc["cpu"][0]) is int, "affinity")
        cores.add(doc["cpu"][0])
        append_samples(doc, previous, role, schedule(role), SETTINGS, data, sources, instructions)
    check(len(cores) == 1, "CPU change")
    return data, sources, instructions


def deltas(data, versions=VERSIONS, settings=SETTINGS):
    for role, name in product(versions, settings):
        b, t, kind = SETTINGS[name]
        d, levels = contrast(data, role, name)
        ref = ORIGINAL if name == "utf8" else EMPTY
        did, band = difference(data, role, name, ref)
        yield dict(
            role=role,
            setting=name,
            binary_mib=b,
            text_mib=t,
            encoding=kind,
            delta=d,
            delta_low=levels[0],
            delta_high=levels[-1],
            pct=d * 100 / median(data["p", name]),
            reference=ref,
            adjusted=did,
            adj_low=band[0],
            adj_high=band[-1],
            **{f"prediction_{m}": expected(name, m) - expected(ref, m) for m in FORMS},
        )


def by_function(data, sources, n=10, *, versions=VERSIONS, settings=SETTINGS):
    """Allocate the exact difference using the same run for each of a process's labels."""
    for role, name in product(versions, settings):
        ref = ORIGINAL if name == "utf8" else EMPTY
        x, y = sources[role, name], sources["p", name]
        x0, y0 = sources[role, ref], sources["p", ref]
        names = set(x) | set(y) | set(x0) | set(y0)
        for what in ["delta", "adjusted"]:
            shifts = {k: x[k] - y[k] - (x0[k] - y0[k] if what == "adjusted" else 0) for k in names}
            goal = (
                contrast(data, role, name)[0]
                if what == "delta"
                else difference(data, role, name, ref)[0]
            )
            check(sum(shifts.values()) == goal, "unbalanced effects")
            top = sorted((k for k in names if shifts[k]), key=lambda k: (-abs(shifts[k]), k))[:n]

            rows = [(i, k, shifts[k], (k,)) for i, k in enumerate(top, 1)]
            rows.append((0, "<other labels>", goal - sum(shifts[k] for k in top), names - set(top)))
            for rank, k, change, mask in rows:
                yield dict(
                    role=role,
                    setting=name,
                    metric=what,
                    reference=ref if what == "adjusted" else "",
                    rank=rank,
                    label=k,
                    effect=change,
                    total=goal,
                    parent=sum(y[q] for q in mask),
                    member=sum(x[q] for q in mask),
                    parent_ref=sum(y0[q] for q in mask) if what == "adjusted" else "",
                    member_ref=sum(x0[q] for q in mask) if what == "adjusted" else "",
                )


def tables(directory):
    data, sources, counts = audit(directory)
    return dict(
        blob_counts=counts,
        blob_deltas=list(deltas(data)),
        blob_models=[residuals(data, role, model) for role, model in product(VERSIONS, FORMS)],
        blob_labels=list(by_function(data, sources)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=HERE / "observations")
    p.add_argument("--output", type=Path, default=ROOT / "replication/results")
    args = p.parse_args()
    result = tables(args.observed)
    for key, rows in result.items():
        write(args.output / (key + ".csv"), rows)
    for row in result["blob_models"]:
        print(row)
