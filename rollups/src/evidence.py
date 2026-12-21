"""Diagnostics for shared baselines, query selection, missing data and workload scope."""

from __future__ import annotations

import argparse
from collections import defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path

from bounds import union_masks
from partial import contrast, horizons, loss
from policies import BUDGETS
from records import ARCHIVE, ROOT, Reader, check, service_flag
from score import write


def min_cover(hits):
    """Smallest number of members covering the attainable union. Empty union costs 0."""
    unique = sorted(set(hits), key=lambda h: (-h.bit_count(), h))
    choices = []
    for h in unique:
        if h and all(h & ~m for m in choices):
            choices.append(h)
    all_bits = union_masks(choices)
    options = {}
    remaining = all_bits
    while remaining:
        key = remaining & -remaining
        options[key] = tuple(v for v in choices if v & key)
        remaining ^= key
    best_order = sorted(options, key=lambda key: len(options[key]))

    @lru_cache(None)
    def recurse(mask):
        if not mask:
            return 0
        bit = next(key for key in best_order if key & mask)
        return 1 + min(recurse(mask & ~row) for row in options[bit])

    return recurse(all_bits)


def scope(e, keys, hits):
    masks = defaultdict(int)
    for idx, k in enumerate(keys):
        masks[e.cells[k]["benchmark"]] |= 1 << idx
    winners = []
    for mask in masks.values():
        scores = [(mask & h).bit_count() for h in hits]
        top = max(scores)
        if top:
            winners.append(set(i for i, s in enumerate(scores) if s == top))
    none_common = bool(winners) and not set.intersection(*winners)
    disjoint = any(not (a & b) for a, b in combinations(winners, 2))
    return dict(
        event=e.pr,
        n=len(hits),
        d=len(keys),
        benchmarks=len(masks),
        reachable_names=len(winners),
        no_common_best=int(none_common),
        disjoint_pair=int(disjoint),
        min_cover=min_cover(hits),
        matches=sum(h.bit_count() for h in hits),
        flags_with_opposite=sum(
            any(e.observed(i, k).hit(sign=-1) for i in range(len(hits))) for k in keys
        ),
    )


def value_row(e, label, hits, keys, weights=None):
    if weights is None:
        weights = [1] * len(keys)

    def mass(mask):
        return sum(w for i, w in enumerate(weights) if mask & (1 << i))

    union = mass(union_masks(hits))
    best = max(map(mass, hits), default=0)
    return dict(
        event=e.pr,
        domain=label,
        d=len(keys),
        eligible=len(hits),
        mass=sum(weights),
        union=union,
        best=best,
        gain=union - best,
        positive=int(union > best),
    )


def weighted_and_sources(e, keys, hits):
    weights = [e.whole[k].shift for k in keys]
    yield value_row(e, "effect_weighted", hits, keys, weights)
    idx = [i for i, m in enumerate(e.meta) if m.tier < 2]
    yield value_row(e, "source", [hits[i] for i in idx], keys)
    # Unique hits have just one positive owner. Repeated flags remain in the denominator.
    duplicate = 0
    seen = 0
    for row in hits:
        duplicate |= row & seen
        seen |= row
    yield value_row(e, "unique", [h & ~duplicate for h in hits], keys)
    # Hiding absolute shifts smaller than half the aggregate is a descriptive check.
    adjusted = []
    for i, row in enumerate(hits):
        adjusted.append(
            sum(
                1 << j
                for j, k in enumerate(keys)
                if (row >> j) & 1
                and 2 * (e.data[i][k].b - e.data[i][k].a) >= e.whole[k].b - e.whole[k].a
            )
        )
    yield value_row(e, "half_size", adjusted, keys)


def placebo(e, keys, hits, unknown):
    complete = not any(unknown)
    eligible = [i for i, m in enumerate(e.meta) if m.tests_only and m.same_diffstat]
    observations = []
    for i in eligible:
        observations.append(
            dict(
                event=e.pr,
                member=e.meta[i].number,
                complete=int(complete),
                d=len(keys),
                known=len(keys) - unknown[i].bit_count(),
                matched=hits[i].bit_count(),
            )
        )
    if not eligible or not complete:
        return observations, []
    pivot = eligible[0]
    retain = [i for i in range(len(hits)) if i != pivot]

    def alternate(k, obs):
        a = e.data[pivot][k].b
        return obs.b > a and service_flag(a, obs.b, e.whole[k].barrier)

    subset = [k for k in keys if alternate(k, e.whole[k])]
    alt = [sum(1 << j for j, k in enumerate(subset) if alternate(k, e.data[i][k])) for i in retain]
    variants = [
        value_row(e, "original", hits, keys),
        value_row(e, "drop_tests", [v for i, v in enumerate(hits) if i not in eligible], keys),
        value_row(e, "drop_anchor", [hits[i] for i in retain], keys),
        value_row(e, "alternate", alt, subset),
    ]
    # A blocked benchmark is allowed to disappear when the reference changes.
    # For direct comparability, no new benchmark is allowed to enter.
    for x in variants:
        x.update(anchor=e.meta[pivot].number, original_d=len(keys), test_rows=len(eligible))
    return observations, variants


def replay_bounds(e, keys, hits, unknown):
    orders = e.orders()
    tiers = [m.tier for m in e.meta]
    complete = int(not any(unknown))
    base = dict(
        event=e.pr,
        d=len(keys),
        observed=int(any(v.bit_count() < len(keys) for v in unknown)),
        complete=complete,
    )
    for name, order in orders.items():
        for rule in ("first", "one_more", "tier"):
            if name != "path" and rule == "tier":
                continue
            low, high = loss(hits, unknown, order, horizons(order, tiers, rule))
            yield dict(**base, contrast=name + "_" + rule, low=low, high=high)
    for name in ("roster", "churn"):
        for k in BUDGETS:
            low, high = contrast(hits, unknown, orders["path"][:k], orders[name][:k])
            yield dict(**base, contrast=f"path_vs_{name}_{k}", low=low, high=high)


def aggregate(reader):
    output = defaultdict(list)
    for e in reader.cohort():
        keys = e.flags()
        if not keys:
            continue
        hits, unknown = e.bits(keys)
        output["partial"].extend(replay_bounds(e, keys, hits, unknown))
        obs, rows = placebo(e, keys, hits, unknown)
        output["test_probes"].extend(obs)
        output["reference"].extend(rows)
        for i, m in enumerate(e.meta):
            v = e.data[i]
            output["availability"].append(
                dict(
                    event=e.pr,
                    member=m.number,
                    d=len(keys),
                    n=len(hits),
                    compared=int(bool(v)),
                    missing_key=sum(k not in v for k in keys),
                    different_base=sum(k in v and v[k].a != e.whole[k].a for k in keys),
                    different_threshold=sum(
                        k in v and v[k].barrier != e.whole[k].barrier for k in keys
                    ),
                    matches=hits[i].bit_count(),
                    unknown=unknown[i].bit_count(),
                )
            )
        if any(unknown):
            continue
        output["strength"].extend(weighted_and_sources(e, keys, hits))
        output["scope"].append(scope(e, keys, hits))
        check(
            (output["scope"][-1]["min_cover"] > 1)
            == (union_masks(hits).bit_count() > max(h.bit_count() for h in hits)),
            "cover equivalence",
        )
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ARCHIVE)
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    arg = parser.parse_args()
    tables = aggregate(Reader(arg.input))
    for name, items in tables.items():
        if items:
            write(arg.output / f"{name}.csv", items)
