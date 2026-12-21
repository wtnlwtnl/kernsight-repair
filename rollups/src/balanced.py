"""Equal-size, within-rollup comparison of matched and non-alerted workloads."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from math import comb
from pathlib import Path
from statistics import mean
from typing import NamedTuple

from records import ROOT, X86, Reader, check
from score import write


class Expectation(NamedTuple):
    size: int
    ways: int
    positive: Fraction
    union: Fraction
    gap: Fraction


def outcomes(strata, members):
    """A stratum gives r and a list of bitmasks of the members matching each key.

    Each count vector starts with |U|, then |H_i|. Every size-r subset
    has unit mass, even when several keys have equal masks.
    """
    if members < 1:
        raise ValueError("need members")
    counts = Counter({(0,) * (members + 1): 1})
    ways = 1
    size = 0
    for r, masks in strata:
        if not 0 <= r <= len(masks):
            raise ValueError("impossible sample size")
        if not all(0 <= x < (1 << members) for x in masks):
            raise ValueError("unknown member")
        if not r:
            continue
        # Pick the quota from this stratum before starting the next.
        ways *= comb(len(masks), r)
        size += r
        layer = [counts] + [Counter() for _ in range(r)]
        available = len(masks)
        for mask, multiplicity in Counter(masks).items():
            available -= multiplicity
            nxt = [Counter() for _ in range(r + 1)]
            visible = [0] + [1 + i for i in range(members) if mask & (1 << i)] if mask else []
            for taken, collection in enumerate(layer):
                lo, hi = max(0, r - taken - available), min(r - taken, multiplicity)
                for add in range(lo, hi + 1):
                    ways_to_add = comb(multiplicity, add)
                    for state, n in collection.items():
                        new = list(state)
                        for j in visible:
                            new[j] += add
                        nxt[taken + add][tuple(new)] += n * ways_to_add
            layer = nxt
        counts = layer[r]
        check(sum(counts.values()) == ways, "incorrect stratum mass")
    if not size:
        raise ValueError("empty comparison")
    union = gain = positive = 0
    for state, n in counts.items():
        difference = state[0] - max(state[1:])
        check(0 <= difference <= state[0] <= size, "invalid state")
        union += n * state[0]
        gain += n * difference
        positive += n * int(difference > 0)
    return Expectation(
        size,
        ways,
        Fraction(positive, ways),
        Fraction(union, ways * size),
        Fraction(gain, ways * size),
    )


def paired(e, by_scenario, upward):
    groups = defaultdict(lambda: [[], []])
    flagged = e.flags()
    controls = e.common(
        k
        for k, v in e.whole.items()
        if e.cells[k]["target"] == X86 and not v.relevant and (not upward or v.b > v.a)
    )
    for side, keys in enumerate((flagged, controls)):
        for k in keys:
            key = (e.cells[k]["benchmark"], e.cells[k]["scenario"] if by_scenario else "")
            groups[key][side].append(k)
    return [
        (name, scenario, min(len(a), len(b)), sorted(a), sorted(b))
        for (name, scenario), (a, b) in sorted(groups.items())
        if a and b
    ]


def mask(e, k):
    check(k in e.common([k]), "missing comparison")
    return sum(1 << i for i, row in enumerate(e.data) if row[k].hit())


def compute(reader):
    pairs = []
    totals = []
    for e in reader.cohort():
        if not e.flags() or len(e.common(e.flags())) != len(e.flags()):
            continue
        for by_scenario in (False, True):
            for upward in (False, True):
                attrs = dict(event=e.pr, scenario=int(by_scenario), upward=int(upward))
                groups = paired(e, by_scenario, upward)
                for name, scenario, r, a, b in groups:
                    pairs.append(
                        dict(
                            **attrs,
                            benchmark=name,
                            level=scenario,
                            quota=r,
                            flagged=" ".join(map(str, a)),
                            control=" ".join(map(str, b)),
                        )
                    )
                t = dict(
                    **attrs,
                    n_members=len(e.meta),
                    d=len(e.flags()),
                    strata=len(groups),
                    size=sum(g[2] for g in groups),
                )
                for j, name in enumerate(("flagged", "control"), 3):
                    info = (
                        outcomes([(g[2], [mask(e, k) for k in g[j]]) for g in groups], len(e.meta))
                        if groups
                        else None
                    )
                    for v in ("ways", "positive", "union", "gap"):
                        t[name + "_" + v] = (
                            (int(info.ways) if v == "ways" else float(getattr(info, v)))
                            if info
                            else None
                        )
                totals.append(t)
    return pairs, totals


def summarize(totals):
    for s in (0, 1):
        for u in (0, 1):
            for minimum in (1, 2):
                items = [
                    r
                    for r in totals
                    if r["scenario"] == s and r["upward"] == u and r["size"] >= minimum
                ]
                d = dict(
                    scenario=s,
                    upward=u,
                    minimum=minimum,
                    events=len(items),
                    paired=sum(r["size"] for r in items),
                )
                for name in ("flagged", "control"):
                    d[name + "_events"] = sum(r[name + "_positive"] for r in items)
                    for v in ("positive", "union", "gap"):
                        d[name + "_" + v] = mean(r[name + "_" + v] for r in items) if items else None
                yield d


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "results")
    args = p.parse_args()
    pairs, totals = compute(Reader())
    check(len(totals) == 73 * 4, "coverage mismatch")
    write(args.output / "matched_groups.csv", pairs)
    write(args.output / "matched_coverage.csv", totals)
    write(args.output / "matched_summary.csv", list(summarize(totals)))
