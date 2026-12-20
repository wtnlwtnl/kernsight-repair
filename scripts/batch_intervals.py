"""Deterministic enclosures for step-up operating characteristics.

The archived integer laws give mutually exclusive outcomes of each
trial. Independence between trials is used only for this illustration.
See docs/batch-proof.md for all losses and the allocation theorem.
"""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

from kernsight import batch

if __package__:
    from . import batch_law as law
else:
    import batch_law as law

UNIT = 10**90
DIGITS = 70
LIMIT = 16
TAIL_TARGET = Fraction(1, 10**65)
FIELDS = ("nonempty", "silent", "any_error", "true", "false", "false_fraction")


def masses(doc, method):
    """Collapse entry outcomes to the smallest batch size and truth."""
    m = len(doc["entries"])
    q = doc["denominator"]
    weights = []
    offered = Counter()
    for _, atoms in doc["entries"]:
        p = Counter()
        bad = Counter()
        for n, k, truth, count in atoms:
            r = batch.table(m, n, "iid", 1, method)[k]
            if r <= m:
                p[r] += count
                if not truth:
                    bad[r] += count
        if sum(p.values()) > q or any(bad[r] < 0 or p[r] < bad[r] for r in set(p) | set(bad)):
            raise ValueError("Invalid marked law")
        offered.update(p)
        weights.append((p, bad))
    return q, weights, offered


def bound(mean, r, m):
    """Falling-factorial Markov bound for independent indicators."""
    if r > m:
        return Fraction(0)
    value = best = Fraction(1)
    for i in range(min(r, 120)):
        value = value * mean / (r - i)
        best = min(best, value)
        if mean >= r - i - 1:
            break
    return best


def ceiling(mean, r, m):
    """Smallest excluded univariate count for the weakest retained threshold."""
    h = r
    while (cap := bound(mean, h, m)) > TAIL_TARGET:
        h += 1
    return h, cap


def transitions(thresholds, cap):
    """Enumerate only cumulative counts still compatible with a winning bin.

    The first count can reach its own threshold. No later count can.
    An offer in bin i increments all counts at i and beyond.
    """
    states = [()]
    limits = (thresholds[1], *thresholds[1:]) if len(thresholds) > 1 else (cap,)
    for h in limits:
        states = [(*s, v) for s in states for v in range(s[-1] if s else 0, h)]
    location = {s: i for i, s in enumerate(states)}
    edges = []
    for start in range(len(thresholds)):
        rows = []
        for i, s in enumerate(states):
            t = (*s[:start], *(v + 1 for v in s[start:]))
            if t in location:
                rows.append((i, location[t]))
        edges.append(rows)
    return [s[0] for s in states], edges


def winner(q, weights, thresholds, cap):
    """Compute return probability, clean mass and false-count moment by R."""
    sizes, edges = transitions(thresholds, cap)
    length = len(sizes)
    if not length:
        raise ValueError("Empty state lattice")
    p = [0] * length
    clean = [0] * length
    false = [0] * length
    p[0] = clean[0] = UNIT
    changes = 0
    for vo, bad in weights:
        # Earlier requirements qualify for the first size too. Weaker
        # categories are used only to rule out a larger winning size.
        first = thresholds[0]
        hits = [
            sum(v for r, v in vo.items() if low < r <= high)
            for low, high in zip((0, *thresholds[:-1]), thresholds, strict=True)
        ]
        miss = sum(v for r, v in bad.items() if r <= first)
        rest = q - sum(hits)
        if rest == q:
            continue
        pn = [x * rest for x in p]
        cn = [x * rest for x in clean]
        fn = [x * rest for x in false]
        for j, num in enumerate(hits):
            if num == 0:
                continue
            false_mass = miss if j == 0 else 0
            good = num - false_mass
            for a, b in edges[j]:
                pn[b] += p[a] * num
                cn[b] += clean[a] * good
                fn[b] += false[a] * num + p[a] * false_mass
        p = [x // q for x in pn]
        clean = [x // q for x in cn]
        false = [x // q for x in fn]
        changes += length
    bins = {}
    for n, t, a, b in zip(sizes, p, clean, false, strict=True):
        if n >= thresholds[0]:
            v = bins.setdefault(n, [0, 0, 0])
            v[0] += t
            v[1] += a
            v[2] += b
    return bins, changes, length


def decimal(n):
    """Serialize an integer multiple of 10^(-DIGITS) without a float conversion."""
    a, b = divmod(n, 10**DIGITS)
    return f"{a}.{b:0{DIGITS}d}"


def interval(value, delta, cap):
    scale = 10**DIGITS
    lo = max(0, (value - delta) * scale // 1)
    hi = min(cap * scale, -(-(value + delta) * scale // 1))
    if hi < lo:
        raise ArithmeticError("Invalid enclosure")
    return [decimal(lo), decimal(hi)]


def evaluate(doc, method, limit=LIMIT):
    q, weights, offered = masses(doc, method)
    m = len(weights)
    schedule = tuple(r for r in sorted(offered) if r <= limit)
    tail = Fraction()
    mean = Fraction()
    for r in sorted(offered):
        mean += Fraction(offered[r], q)
        if r > limit:
            tail += bound(mean, r, m)
    total = Counter()
    log = []
    cells = 0
    for i, r in enumerate(schedule):
        cap = None
        if i == len(schedule) - 1:
            mu = Fraction(sum(offered[h] for h in schedule), q)
            cap, loss = ceiling(mu, r, m)
            tail += loss
        bins, ops, length = winner(q, weights, schedule[i:], cap)
        cells += ops
        log.append([r, cap, length, ops])
        for k, (p, good, bad) in bins.items():
            total["nonempty"] += p
            total["any_error"] += p - good
            total["false"] += bad
            total["true"] += k * p - bad
            total["false_fraction"] += Fraction(bad, k)
    total["silent"] = UNIT - total["nonempty"]
    delta = Fraction(cells * (m + 1), UNIT)
    if (m + 1) * tail + delta > Fraction(1, 10**13):
        raise ArithmeticError("The requested truncation is too coarse")
    bounds = {}
    for name in FIELDS:
        width = m if name in ("true", "false") else 1
        bounds[name] = interval(Fraction(total[name], UNIT), delta + width * tail, width)
    return {
        "enclosures": bounds,
        "retained": log,
        "skipped": sorted(r for r in offered if r > limit),
        "probability_lost_at_most": interval(0, tail, 1)[1],
        "rounding_at_most": interval(0, delta, 1)[1],
    }


def run(out, verify):
    with gzip.open(out / law.ARCHIVE, "rt") as f:
        laws = json.load(f)
    baseline = json.loads((out / "study.json").read_text())
    result = {"scale": str(UNIT), "digits": DIGITS, "limit": LIMIT, "strata": {}}
    for group, doc in laws.items():
        case = result["strata"][group] = {}
        for method in batch.METHODS:
            old = baseline["strata"][group][method]
            record = case[method] = evaluate(doc, method)
            estimates = {}
            for field, (lo, hi) in record["enclosures"].items():
                estimates[field] = (float(lo) + float(hi)) / 2
                if field == "nonempty":
                    continue
                for key in ("independent", "estimate"):
                    if key not in old:
                        continue
                    if key == "independent":
                        expected, tol = old[key][field], 6e-10
                    else:
                        point = old[key][field]
                        expected, tol = point["mean"], 8 * point["se"] + 20 / baseline["replicates"]
                    if not float(lo) - tol <= expected <= float(hi) + tol:
                        raise ArithmeticError(f"{group} {method} {field} fails {key}")
            print(group, method, *(f"{estimates[k]:.7g}" for k in FIELDS), flush=True)
    path = out / "intervals.json"
    if verify:
        if result != json.loads(path.read_text()):
            raise ValueError("Enclosures changed")
    else:
        with path.open("x") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("results/batch"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    run(args.out, args.verify)
