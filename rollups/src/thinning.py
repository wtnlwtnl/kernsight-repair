"""Which tighter filters lose more opportunities than equally small random subsets?"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from math import comb, prod
from pathlib import Path

from bounds import union_masks
from cycles import load as cycle_table
from records import ARCHIVE, ROOT, Reader, check, rows
from score import write


def intersection_coefficients(sets):
    """Count the union of 'all sampled keys lie in this set' events."""
    coeff = Counter()
    for allowed in sorted(set(sets), key=int.bit_count, reverse=True):
        delta = Counter({allowed: 1})
        for earlier, value in coeff.items():
            delta[allowed & earlier] -= value
        coeff.update(delta)
        for term in delta:
            if not coeff[term]:
                del coeff[term]
    return coeff


def counts(masks, size, selected, groups):
    """Return positive selections, total eligible selections and actual gain.

    Each member has a mask over size keys. A quota for each stratum
    is defined by counting the corresponding bits of selected.
    """
    full = (1 << size) - 1
    check(masks and all(0 <= v <= full for v in [selected, *masks]), "coverage masks")
    check(len(groups) == size, "stratification")
    strata = defaultdict(int)
    for i, group in enumerate(groups):
        strata[group] |= 1 << i
    quotas = [(g, (selected & g).bit_count()) for g in strata.values() if g & selected]

    def ways(allowed):
        return prod(comb((g & allowed).bit_count(), quota) for g, quota in quotas)

    total = ways(full)
    matched = union_masks(masks)
    actual = (selected & matched).bit_count() - max((selected & a).bit_count() for a in masks)
    coeff = intersection_coefficients([a | (full ^ matched) for a in masks])
    positive = total - sum(w * ways(mask) for mask, w in coeff.items())
    check(0 <= positive <= total and total, "selection count")
    check((positive > 0 if actual else positive < total), "observed subset impossible")
    return positive, total, actual


def distribution(pairs):
    """Exact probability mass for sum of independent, unequal Bernoulli draws."""
    weights = [1]
    scale = 1
    for wins, total in pairs:
        check(0 <= wins <= total and total > 0, "invalid count")
        scale *= total
        weights = [
            p * wins + q * (total - wins) for p, q in zip([0] + weights, weights + [0], strict=True)
        ]
    check(sum(weights) == scale, "invalid mass")
    return [Fraction(n, scale) for n in weights]


def quantile(mass, p):
    check(0 < p <= 1, "quantile")
    subtotal = 0
    for n, w in enumerate(mass):
        subtotal += w
        if subtotal >= p:
            return n
    raise ValueError("incomplete mass")


def trace_tables(folder):
    def group(name, condition):
        result = defaultdict(dict)
        for r in rows(folder / name):
            if r["kind"] == "flag" and condition(r):
                result[int(r["event"])][int(r["cell"])] = r
        return result

    return group("trace_fits.csv", lambda r: r["complete"] == "1" and r["w"] == "5"), group(
        "segmentation_keys.csv", lambda r: True
    )


def conditions(e, cyc, centered, cut):
    flags = tuple(sorted(e.flags()))

    def mask(keys, test):
        return sum(1 << j for j, k in enumerate(keys) if test(k))

    def ordinary(keys, selected):
        return keys, selected, e.bits(keys)[0]

    instr = e.bits(flags)[0]
    check(set(flags) == set(centered) == set(cut), "alignment with original panel")
    for bp in (10, 20, 50):
        label = f"floor_{bp}"
        keep = mask(flags, lambda k, b=bp: e.whole[k].hit(b))
        yield label, "original", flags, keep, instr
        yield label, "strict", flags, keep, e.bits(flags, bp=bp)[0]
    event = cyc[e.pr, e.pr]
    data = [cyc[e.pr, m.number] for m in e.meta]
    check(all(row[k].a == event[k].a for row in data for k in flags), "cycles alignment")
    for name, test in (("rise", lambda v: v.b > v.a), ("flag", lambda v: v.hit())):
        keep = mask(flags, lambda k, t=test: t(event[k]))
        label = "cycle_" + name
        yield label, "original", flags, keep, instr
        subset = [mask(flags, lambda k, r=r, t=test: t(r[k])) for r in data]
        yield label, "strict", flags, keep, [a & b for a, b in zip(instr, subset, strict=True)]

    def step(k):
        r = centered[k]
        return r["status"] == "ok" and all(
            r[stat] == "5" and int(r[stat + "_sign"]) > 0 for stat in ("l1", "l2")
        )

    yield "centered", "original", flags, mask(flags, step), instr
    yield "full", "original", flags, mask(flags, lambda k: cut[k]["full"] == "++"), instr
    for horizon in (3, 5, 10, 20):
        label = f"post_{horizon}"
        for support in ("all", "common"):
            keys = tuple(k for k in flags if support == "all" or cut[k][label] != "na")
            keep = mask(keys, lambda k, t=label: cut[k][t] == "++")
            yield label + "_" + support, "original", *ordinary(keys, keep)


def evaluate(reader, folder=ROOT / "results", cycles=ROOT / "cycles"):
    _, cyc = cycle_table(cycles)
    centered, cuts = trace_tables(folder)
    for e in reader.cohort():
        if not e.flags() or len(e.common(e.flags())) != len(e.flags()):
            continue
        for rule, members, keys, keep, masks in conditions(e, cyc, centered[e.pr], cuts[e.pr]):
            hit = union_masks(masks)
            names = [e.cells[k]["benchmark"] for k in keys]
            for design, group in (
                ("size", [None] * len(keys)),
                ("matched", [bool(hit & (1 << j)) for j in range(len(keys))]),
                ("benchmark", names),
                ("scenario", [(e.cells[k]["benchmark"], e.cells[k]["scenario"]) for k in keys]),
            ):
                pos, ways, gain = counts(masks, len(keys), keep, group)
                yield dict(
                    rule=rule,
                    members=members,
                    design=design,
                    event=e.pr,
                    flags=len(keys),
                    kept=keep.bit_count(),
                    matched=(hit & keep).bit_count(),
                    gain=gain,
                    positive_selections=pos,
                    selections=ways,
                    probability=pos / ways,
                )


def summarize(data):
    by = defaultdict(list)
    for r in data:
        by[r["rule"], r["members"], r["design"]].append(r)
    for (rule, members, design), table in by.items():
        pairs = [(r["positive_selections"], r["selections"]) for r in table]
        mass = distribution(pairs)
        mean = sum(i * w for i, w in enumerate(mass))
        check(mean == sum(Fraction(a, b) for a, b in pairs), "mean mismatch")
        yield dict(
            rule=rule,
            members=members,
            design=design,
            rollups=len(table),
            available=sum(r["flags"] for r in table),
            kept=sum(r["kept"] for r in table),
            nonempty=sum(r["kept"] > 0 for r in table),
            at_least_two=sum(r["kept"] >= 2 for r in table),
            matched_two=sum(r["matched"] >= 2 for r in table),
            positive=sum(r["gain"] > 0 for r in table),
            variable=sum(0 < a < b for a, b in pairs),
            random_mean=float(mean),
            low=quantile(mass, Fraction(1, 40)),
            high=quantile(mass, Fraction(39, 40)),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "results")
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    a = parser.parse_args()
    raw = list(evaluate(Reader(ARCHIVE), a.input))
    summary = list(summarize(raw))
    write(a.output / "thinning.csv", raw)
    write(a.output / "thinning_summary.csv", summary)
    print(f"{len(raw)} rollup-level calculations, {len(summary)} comparisons")
