"""Limits of arbitrary additive scores on measured four-member source tables.

All certificates and thresholds use integer arithmetic. The optional SciPy
recheck uses the primal linear programs and does not see the certificates.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from fractions import Fraction
from functools import cache
from itertools import combinations
from math import gcd, isclose
from pathlib import Path
from typing import NamedTuple

from decision_audit import LEVELS, ROOT, SETS, menus, triples, verify
from score import write

STATES = tuple(range(16))
DESIGN = tuple((1, *(int(c) for c in f"{i:04b}")) for i in STATES)
TRACKS = ("median", "range", "rebuild")


class Balance(NamedTuple):
    plus: tuple[tuple[int, int], ...]
    minus: tuple[tuple[int, int], ...]
    mass: int
    pos: int
    neg: int


def reverse(c):
    return Balance(c.minus, c.plus, c.mass, c.neg, c.pos)


def circuit_table(x):
    """Use signed minors of independent columns to recover all minimal dependencies."""
    n = len(x)
    columns = tuple(range(len(x[0])))

    @cache
    def det(rows, cols):
        if not rows:
            return 1
        a = x[rows[0]]
        return sum(
            (-1) ** i * a[j] * det(rows[1:], cols[:i] + cols[i + 1 :])
            for i, j in enumerate(cols)
            if a[j]
        )

    out = []
    for size in range(2, len(columns) + 2):
        for ids in combinations(range(n), size):
            for cols in combinations(columns, size - 1):
                v = tuple((-1) ** i * det(ids[:i] + ids[i + 1 :], cols) for i in range(size))
                if not any(v):
                    continue
                # The first nonzero minor proves rank >= size-1. If there
                # is a dependency it must be proportional to this vector.
                if not all(v) or any(sum(x[j][k] * w for j, w in zip(ids, v)) for k in columns):
                    break
                scale = gcd(*v) * (1 if v[0] > 0 else -1)
                a = tuple((j, w // scale) for j, w in zip(ids, v) if w * scale > 0)
                b = tuple((j, -w // scale) for j, w in zip(ids, v) if w * scale < 0)
                norm = sum(w for _, w in a + b)
                out.append(Balance(a, b, norm, sum(1 << j for j, _ in a), sum(1 << j for j, _ in b)))
                break
    det.cache_clear()
    return sorted(out, key=lambda c: (c.mass, len(c.plus) + len(c.minus), c.plus, c.minus))


@cache
def circuits():
    return circuit_table(DESIGN)


def residual(lo, hi, balances=None):
    """Minimax absolute distance to the observed intervals, in instructions."""
    best, winner = Fraction(), None
    for c in circuits() if balances is None else balances:
        plus_lo = sum(w * lo[i] for i, w in c.plus)
        minus_hi = sum(w * hi[i] for i, w in c.minus)
        d = plus_lo - minus_hi
        if d < 0:
            d = sum(w * lo[i] for i, w in c.minus) - sum(w * hi[i] for i, w in c.plus)
            if d > 0:
                c = reverse(c)
        if d * best.denominator > best.numerator * c.mass:
            best, winner = Fraction(d, c.mass), c
    return best, winner


def incompatible(passes, failures, balances=None):
    """Positive side fails the cap, negative side passes it. Unknown labels may be ignored."""
    yes = sum(1 << j for j in passes)
    no = sum(1 << j for j in failures)
    verify(yes & no == 0, "state both passes and fails")
    for c in circuits() if balances is None else balances:
        if c.pos & no == c.pos and c.neg & yes == c.neg:
            return c
        if c.pos & yes == c.pos and c.neg & no == c.neg:
            return reverse(c)
    return None


def lp_fit(lo, hi, parent):
    """Solve the primal Chebyshev approximation separately, in basis points."""
    from scipy.optimize import linprog

    start = lo[0]
    rows = []
    rhs = []
    for x, lower, upper in zip(DESIGN, lo, hi, strict=True):
        rows.extend([(*x, -1), (*(-a for a in x), -1)])
        rhs.extend([(upper - start) * 1e4 / parent, (start - lower) * 1e4 / parent])
    opt = linprog(
        [0] * 5 + [1], A_ub=rows, b_ub=rhs, bounds=[(None, None)] * 5 + [(0, None)], method="highs"
    )
    verify(opt.success, opt.message)
    return opt.fun


def lp_separable(passes, failures):
    from scipy.optimize import linprog

    if not passes or not failures:
        return True
    lhs = [DESIGN[i] for i in passes] + [tuple(-a for a in DESIGN[i]) for i in failures]
    fit = linprog([0] * 5, A_ub=lhs, b_ub=[-1] * len(lhs), bounds=(None, None), method="highs")
    verify(fit.status in (0, 2), fit.message)
    return fit.success


def states(m):
    if m["event"] == 165760:
        return [("A-" if i >= 8 else "Z-") + f"{i % 8:03b}" for i in STATES]
    return [f"{i:04b}" for i in STATES]


def repeat_values(root, m):
    if m["event"] != 165760:
        return m["counts"]["rebuild"]
    record = "repeat" if m["mode"] == "object" else "A-111"
    r = json.loads((root / "factorial/observations" / (record + ".json")).read_bytes())
    return {
        k: triples([j for j in r["observations"] if j["input"] == k and not j["status"]])
        for k in m["keys"]
        if m["mode"] == "object" or not k.startswith("hello")
    }


def intervals(m, extra, key, track):
    verify(track in TRACKS, "unknown range")
    rng = {}
    for state, v in m["counts"].items():
        a, b, c = v[key]
        if track == "rebuild" and state == m["whole"] and key in extra:
            u, _, w = extra[key]
            a, c = min(a, u), max(c, w)
        rng[state] = (b, b) if track == "median" else (a, c)
    return rng


def certain(labels, ranges, ref, a, b):
    yes, no = [], []
    left, right = ranges[ref]
    for j, id_ in enumerate(labels):
        lo, hi = ranges[id_]
        if id_ == ref or hi * b <= left * (b + a):
            yes.append(j)
        elif lo * b > right * (b + a):
            no.append(j)
    return yes, no


def describe(c, labels, lo, hi):
    def expr(side, values):
        return " ".join(f"{w}*{labels[i]}@{values[i]}" for i, w in side)

    return dict(
        mass=c.mass if c else 0,
        above=expr(c.plus, lo) if c else "",
        below=expr(c.minus, hi) if c else "",
    )


def analyze(root, m, lp=False):
    extra = repeat_values(root, m)
    labels = states(m)
    err, threshold = [], []
    for key, meta in m["keys"].items():
        parent = m["counts"][m["parent"]][key][1]
        ref = m["whole"] if meta["group"] == "protect" else m["parent"]
        caps = {k: (v, 10000) for k, v in LEVELS.items()}
        if "transferred" in meta:
            caps["service"] = meta["transferred"]
        for track in TRACKS:
            ranges = intervals(m, extra, key, track)
            lo, hi = zip(*(ranges[n] for n in labels), strict=True)
            context = dict(
                event=m["event"],
                mode=m["mode"],
                cell=key,
                group=meta["group"],
                family=meta["family"],
                track=track,
                extra_W=int(track == "rebuild" and key in extra),
                parent=parent,
            )
            gap, cert = residual(lo, hi)
            bp = gap * 10000 / parent
            if lp:
                verify(
                    isclose(float(bp), lp_fit(lo, hi, parent), abs_tol=2e-6),
                    f"primal disagrees on {context}",
                )
            err.append(
                dict(
                    **context,
                    instructions_num=gap.numerator,
                    instructions_den=gap.denominator,
                    minimum_bp=float(bp),
                    **describe(cert, labels, lo, hi),
                )
            )
            for level, (a, b) in caps.items():
                yes, no = certain(labels, ranges, ref, a, b)
                bad = incompatible(yes, no)
                if lp:
                    verify(
                        (bad is None) == lp_separable(yes, no), f"threshold LP at {context}, {level}"
                    )
                threshold.append(
                    dict(
                        **context,
                        tolerance=level,
                        cap_num=a,
                        cap_den=b,
                        ref=ref,
                        ref_low=ranges[ref][0],
                        ref_high=ranges[ref][1],
                        passed=len(yes),
                        failed=len(no),
                        ambiguous=16 - len(yes) - len(no),
                        contradiction=int(bad is not None),
                        **describe(bad, labels, lo, hi),
                    )
                )
    return err, threshold


def totals(errors, threshold):
    groups = sorted({(r["event"], r["mode"], r["track"]) for r in errors})
    for event, mode, track in groups:

        def select(r, e=event, k=mode, t=track):
            return r["event"] == e and r["mode"] == k and r["track"] == t

        sub = list(filter(select, errors))
        vals = [
            Fraction(r["instructions_num"] * 10000, r["instructions_den"] * r["parent"]) for r in sub
        ]
        worst = max(range(len(vals)), key=vals.__getitem__)
        caps = list(filter(select, threshold))
        for level in dict.fromkeys(r["tolerance"] for r in caps):
            items = [r for r in caps if r["tolerance"] == level]
            verify(len(items) == len(vals), "cap coverage")
            yield dict(
                event=event,
                mode=mode,
                track=track,
                n=len(vals),
                **{f"over{bp}": sum(v > bp for v in vals) for bp in (0, 1, 10, 20)},
                max_bp=float(vals[worst]),
                worst_cell=sub[worst]["cell"],
                tolerance=level,
                with_both=sum(min(r["passed"], r["failed"]) > 0 for r in items),
                nonseparable=sum(r["contradiction"] for r in items),
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--event", type=int, nargs="+", choices=tuple(SETS), default=tuple(SETS))
    p.add_argument("--output", type=Path, default=ROOT / "controls/results")
    p.add_argument("--lp", action="store_true", help="check with independent SciPy linear programs")
    args = p.parse_args()
    if (
        set(args.event) != set(SETS)
        and args.output.resolve() == (ROOT / "controls/results").resolve()
    ):
        p.error("Please keep individual tests outside the released directory.")
    print(
        "Balanced dependencies by support size",
        dict(sorted(Counter(len(c.plus) + len(c.minus) for c in circuits()).items())),
    )
    errors, threshold = [], []
    for event in args.event:
        for menu in menus(args.root, event):
            a, b = analyze(args.root, menu, args.lp)
            errors.extend(a)
            threshold.extend(b)
            print(event, menu["mode"], len(a), "cost checks", len(b), "label checks")
    for name, rows in [
        ("additivity", errors),
        ("separability", threshold),
        ("summary", list(totals(errors, threshold))),
    ]:
        write(args.output / (name + ".csv"), rows)
