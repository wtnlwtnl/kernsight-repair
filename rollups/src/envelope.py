"""Empirical test of two-anchor bracketing and the safety of skipping a subset build."""

from __future__ import annotations

from fractions import Fraction
from statistics import median

from decisions import DROPS, LETTERS, Cost, best, thresholds
from records import check

INTERIOR = tuple(s for s in DROPS if len(s) in (1, 2))
ORDER = {"clear": 0, "measure": 1, "fail": 2}


def propagate(terms):
    """Extrema of a signed linear combination. Each random quantity appears once."""
    lo, center, hi = 0, 0, 0
    for k, p in terms:
        center += k * p.mid
        lo += k * (p.low if k >= 0 else p.high)
        hi += k * (p.high if k >= 0 else p.low)
    return Cost(lo, center, hi)


def bracket(menu, s, key):
    """Fit without access to the unknown response for this state."""
    check(menu.complete and s in INTERIOR, "four-member interior only")
    p = menu.values[menu.parent][key]
    w = menu.values[menu.whole][key]
    kept = [menu.values[menu.additions[c]][key] for c in LETTERS if c not in s]
    removed = [menu.values[menu.additions[c]][key] for c in s]
    lower_anchor = propagate([(1 - len(kept), p)] + [(1, v) for v in kept])
    upper_anchor = propagate([(1, w), (len(removed), p)] + [(-1, v) for v in removed])
    check(
        lower_anchor.mid == menu.predict("remain", s, key)
        and upper_anchor.mid == menu.predict("subtract", s, key),
        "different anchors",
    )
    return lower_anchor, upper_anchor


def excursions(menu, keys):
    for s in INTERIOR:
        v = menu.states[s]
        for k in keys:
            x, y = bracket(menu, s, k)
            obs = menu.values[v][k]
            p = menu.values[menu.parent][k].mid
            lo, hi = sorted((x.mid, y.mid))
            wide_lo = min(x.low, y.low)
            wide_hi = max(x.high, y.high)
            gap = max(0, lo - obs.mid, obs.mid - hi)
            conservative = max(0, wide_lo - obs.high, obs.low - wide_hi)
            check(0 <= conservative <= gap, "interval containment")
            yield dict(
                state=v,
                removed=s,
                retained=4 - len(s),
                cell=k,
                parent=p,
                observed=obs.mid,
                remain=x.mid,
                subtract=y.mid,
                low=lo,
                high=hi,
                wide_low=wide_lo,
                wide_high=wide_hi,
                outside_ir=gap,
                outside_bp=10000 * gap / p,
                still_outside_ir=conservative,
                still_outside_bp=10000 * conservative / p,
                large=int(gap * 10000 > 20 * p),
                still_large=int(conservative * 10000 > 20 * p),
            )


def describe(rows):
    for n in [2, 3, None]:
        sub = [r for r in rows if not n or r["retained"] == n]
        yield dict(
            retained=n or "both",
            n=len(sub),
            outside=sum(r["outside_ir"] > 0 for r in sub),
            still_outside=sum(r["still_outside_ir"] > 0 for r in sub),
            large=sum(r["large"] for r in sub),
            still_large=sum(r["still_large"] for r in sub),
            median_bp=median(r["outside_bp"] for r in sub),
            max_bp=max(r["outside_bp"] for r in sub),
            max_still_bp=max(r["still_outside_bp"] for r in sub),
        )


def classify(x, y, caps):
    check(x.keys() == y.keys() == caps.keys() and caps, "matched targets")
    if all(max(x[k], y[k]) <= limit for k, limit in caps.items()):
        return "clear"
    if any(min(x[k], y[k]) > limit for k, limit in caps.items()):
        return "fail"
    return "measure"


def choose(menu, keys, tolerances):
    limits = {k: (1 + tolerances[k]) * menu.values[menu.parent][k].mid for k in keys}

    def passing(row):
        return all(row[k] <= v for k, v in limits.items())

    actual = {s: passing({k: menu.values[menu.states[s]][k].mid for k in keys}) for s in DROPS}
    flags = {}
    estimates = {}
    for s in INTERIOR:
        x = {k: menu.predict("remain", s, k) for k in keys}
        y = {k: menu.predict("subtract", s, k) for k in keys}
        tag = classify(x, y, limits)
        flags[s] = tag
        estimates[s] = dict(
            remain=passing(x),
            subtract=passing(y),
            agreement=actual[s] if tag == "measure" else tag == "clear",
        )
    return actual, flags, estimates


def measured_first(actual, flags):
    """All methods know P, W and the four isolated additions, and query only the interior."""
    check(actual[LETTERS], "parent must pass the upper limits")
    if actual[""]:
        return dict(
            minimum=0,
            priority=0,
            roster=0,
            uniform=0.0,
            priority_winner="",
            roster_winner="",
            order_tested="",
        )
    prior = sorted(INTERIOR, key=lambda s: (len(s), ORDER[flags[s]], s))
    known = [s for s in DROPS if len(s) >= 3]

    def prefix(order):
        z = next(s for s in [*order, *known] if actual[s])
        return z, order[: order.index(z) + 1] if z in order else order

    a, prio = prefix(prior)
    b, plain = prefix(list(INTERIOR))
    check(len(a) == len(b) == min(len(s) for s in DROPS if actual[s]), "wrong winner")
    expected = Fraction(0)
    for i in (1, 2):
        avail = [s for s in INTERIOR if len(s) == i]
        success = sum(actual[s] for s in avail)
        if success:
            expected += Fraction(len(avail) + 1, success + 1)
            break
        expected += len(avail)
    return dict(
        minimum=len(a),
        priority=len(prio),
        roster=len(plain),
        uniform=float(expected),
        priority_winner=a,
        roster_winner=b,
        order_tested=" ".join(prio),
    )


def report(menu, keys, transferred):
    individual = []
    choices = []
    queries = []
    edits = menu.edits()
    for level, caps in thresholds(keys, transferred=transferred):
        actual, flags, estimates = choose(menu, keys, caps)
        true_names = {menu.states[s] for s in DROPS if actual[s]}
        truth = best(true_names, edits)
        for s in INTERIOR:
            individual.append(
                dict(
                    tolerance=level,
                    state=menu.states[s],
                    removed=s,
                    retained=4 - len(s),
                    predicted=flags[s],
                    needed=int(flags[s] == "measure"),
                    measured_pass=int(actual[s]),
                    **{a: int(v) for a, v in estimates[s].items()},
                )
            )
        for method in ("all", "remain", "subtract", "agreement"):
            belief = actual.copy()
            if method != "all":
                belief.update({s: r[method] for s, r in estimates.items()})
            names = {menu.states[s] for s in DROPS if belief[s]}
            answer = best(names, edits)
            required = (
                10
                if method == "all"
                else sum(t == "measure" for t in flags.values())
                if method == "agreement"
                else 0
            )
            choices.append(
                dict(
                    tolerance=level,
                    method=method,
                    known=6,
                    measure=required,
                    false_clear=len(names - true_names),
                    false_alarm=len(true_names - names),
                    **answer.report(),
                    real_size=truth.size,
                    real_ties=" ".join(truth.ties),
                    same_size=int(answer.size == truth.size),
                    same_ties=int(answer.ties == truth.ties),
                    invalid_ties=len(set(answer.ties) - true_names),
                )
            )
        queries.append(dict(tolerance=level, **measured_first(actual, flags)))
    return dict(interior=individual, skipping=choices, ordering=queries)


def analyze(menu, keys, transferred):
    outside = list(excursions(menu, keys))
    return dict(
        brackets=outside, bracket_summary=list(describe(outside)), **report(menu, keys, transferred)
    )
