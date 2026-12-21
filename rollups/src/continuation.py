"""Matched first-hit prefix, equal continuation allowance, exact random competition."""

from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
from math import comb
from pathlib import Path
from typing import NamedTuple

from bounds import union_masks
from records import ARCHIVE, ROOT, Reader, check
from score import write


class Result(NamedTuple):
    count: float
    missed: float
    queries: float


def fixed(found, remaining, cap, d):
    union = found | union_masks(remaining)
    used = 0
    for cell in remaining[:cap]:
        if found.bit_count() == d:
            break
        found |= cell
        used += 1
    return Result(found.bit_count(), int(found != union), used)


def uniform(found, remaining, cap, d):
    """All k-subsets are equally likely at each prefix length k."""
    size = len(remaining)
    check(0 <= cap <= size and d > 0, "invalid allowance")
    union = found | union_masks(remaining)
    check(0 <= union < 1 << d, "out of range")
    counts = [Counter({found: 1})] + [Counter() for _ in range(cap)]
    for j, h in enumerate(remaining):
        for k in range(min(j + 1, cap), 0, -1):
            for u, ways in counts[k - 1].items():
                counts[k][u | h] += ways
    check(all(sum(group.values()) == comb(size, k) for k, group in enumerate(counts)), "subset DP")
    full = (1 << d) - 1
    # E[cost] = sum_{j=0}^{cap-1} P(the j-subset has not covered D).
    cost = sum(Fraction(comb(size, k) - counts[k][full], comb(size, k)) for k in range(cap))
    last = counts[-1]
    denom = comb(size, cap)
    return Result(
        sum(k.bit_count() * n for k, n in last.items()) / denom,
        (denom - last[union]) / denom,
        float(cost),
    )


def continue_panel(e, keys):
    hits, unknown = e.bits(keys)
    check(len(keys) > 0 and not any(unknown), "incomplete")
    orders = e.orders()
    seq = orders["path"]
    d = len(keys)
    end = next((j for j, i in enumerate(seq, 1) if hits[i]), len(seq))
    seen = set(seq[:end])
    remain = seq[end:]
    first = hits[seq[end - 1]]
    tier = e.meta[seq[end - 1]].tier
    for policy, cap in [
        ("one_more", min(1, len(remain))),
        ("tier", sum(e.meta[i].tier == tier for i in remain)),
    ]:
        if first.bit_count() == d:
            cap = 0
        ways = {k: [hits[v] for v in order if v not in seen] for k, order in orders.items()}
        values = {k: fixed(first, v, cap, d) for k, v in ways.items()}
        values["uniform"] = uniform(first, ways["path"], cap, d)
        for label, r in values.items():
            yield dict(
                event=e.pr,
                d=d,
                rule=policy,
                order=label,
                prefix=end,
                initial=first.bit_count(),
                cap=cap,
                alternatives=int(0 < cap < len(remain)),
                queries=end + r.queries,
                coverage=r.count / d,
                missed=r.missed,
            )


def analyze(archive, out, estimates):
    import pandas as pd

    from summarize import Resampler

    result = []
    for e in Reader(archive).cohort():
        k = e.flags()
        if k and len(e.common(k)) == len(k):
            result.extend(continue_panel(e, k))
    write(out / "continuations.csv", result)
    f = pd.DataFrame(result)
    meta = pd.read_csv(out / "cohort.csv").set_index("event")
    stop = pd.read_csv(out / "stop.csv")
    week = pd.to_datetime(meta.merged, utc=True).dt.strftime("%G-%V")
    rng = Resampler(week)
    paired = []
    avgs = []
    for policy, sub in f.groupby("rule"):
        base = sub[sub.order == "path"].set_index("event").sort_index()
        same = stop[stop.policy == "path_" + policy].set_index("event").sort_index()
        check(
            base.index.equals(same.index)
            and (same.queries == base.queries).all()
            and ((same.matched / base.d - base.coverage).abs() < 1e-10).all()
            and (same.missed_any == base.missed).all(),
            "stopping replay mismatch",
        )
        for label, g in sub.groupby("order"):
            r = g.set_index("event").sort_index()
            avgs.append(
                dict(
                    rule=policy,
                    order=label,
                    n=len(g),
                    slot_events=int(r.cap.gt(0).sum()),
                    choice_events=int(r.alternatives.sum()),
                    allowance=(r.prefix + r.cap).mean(),
                    cost=r.queries.mean(),
                    coverage=r.coverage.mean(),
                    missed=r.missed.mean(),
                )
            )
            if label != "path":
                for metric in ("coverage", "missed", "queries"):
                    paired.append(
                        rng.paired(base[metric] - r[metric], f"{policy}_{metric}_path_minus_{label}")
                    )
    write(estimates / "continuations.csv", avgs)
    write(estimates / "continuation_pairs.csv", paired)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, default=ARCHIVE)
    p.add_argument("--out", type=Path, default=ROOT / "results")
    p.add_argument("--estimates", type=Path, default=ROOT / "estimates")
    args = p.parse_args()
    analyze(args.archive, args.out, args.estimates)
