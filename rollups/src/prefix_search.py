"""Find and recheck a boundary change by bisection in every order of four PRs."""

from __future__ import annotations

import itertools
from statistics import median

from decisions import LETTERS, Cost, Menu, best, passing, thresholds
from records import check
from search import Oracle


def boundaries(order, ok):
    """Yield the cumulative removal set and rechecked verdict at each step.

    A prefix ends just before active[mid]. The suffix and all previous
    removals are absent. We know only two opposite endpoints, so do not
    infer the states of any unqueried prefixes.
    """
    check("".join(sorted(order)) == LETTERS, "expected one occurrence of each PR")
    removed = ""
    active = order
    if ok(removed):
        yield removed, True
        return
    check(ok(order), "need a passing parent")
    while active:
        low, high = 0, len(active)
        while high - low > 1:
            mid = (low + high) // 2
            if ok(removed + active[mid:]):
                low = mid
            else:
                high = mid
        removed += active[low]
        active = active[:low] + active[high:]
        passed = ok(removed)
        yield removed, passed
        if passed:
            return
    raise ValueError("unexpected failing parent")


def trials(states, passed, reference):
    """Use only passed during search. Score median agreement after each replay."""
    optimum = best(reference, {v: len(k) for k, v in states.items()})
    check(states[LETTERS] in reference and states[LETTERS] in passed, "invalid reference")
    for p in itertools.permutations(LETTERS):
        order = "".join(p)
        oracle = Oracle(states, passed)
        steps = boundaries(order, oracle)
        first, early = next(steps)
        first_cost = len(oracle.tried)
        final = first
        for cumulative, _ in steps:
            final = cumulative
        state = states["".join(sorted(final))]
        check(state in passed, "unchecked outcome")
        success = state in reference
        first_name = states[first]
        yield dict(
            order=order,
            **optimum.report(),
            zero=int(not first),
            first=first_name,
            queries_first=first_cost,
            first_success=int(early),
            first_valid=int(first_name in reference),
            trajectory=final,
            chosen=state,
            edits=len(final),
            valid=int(success),
            optimal=int(state in optimum.ties),
            unnecessary=len(final) - optimum.size if success else None,
            queries=len(oracle.tried),
            visited=" ".join(oracle.tried),
        )


def first_menu(menu, readings):
    points = {state: {} for state in menu.values}
    for row in readings:
        if row["state"] == "rebuild":
            continue
        x = row["first"]
        k = row["cell"]
        info = menu.values[row["state"]][k]
        check(info.low <= x <= info.high and k not in points[row["state"]], "first reading")
        points[row["state"]][k] = Cost(x, x, x)
    check(all(points[s].keys() == menu.values[s].keys() for s in points), "missing first reading")
    return Menu(points, menu.parent, menu.states, menu.additions)


def analyze(menu, keys, caps, readings):
    check(menu.complete, "need the entire rollup")
    excess = {m: menu.excesses(keys, method=m) for m in ("observed", "range")}
    if readings:
        excess["first"] = first_menu(menu, readings).excesses(keys)
    eligible = set(menu.values)
    data = []
    summary = []
    for pct, cap in thresholds(keys, transferred=caps):
        actual = passing(excess["observed"], eligible, cap)
        for method, values in excess.items():
            passed = passing(values, eligible, cap)
            reference = actual if method == "first" else passed
            context = dict(tolerance=pct, method=method)
            block = list(trials(menu.states, passed, reference))
            data.extend(dict(**context, **r) for r in block)
            a = block[0]
            check(a["order"] == LETTERS and len(block) == 24, "bad comparison")
            summary.append(
                dict(
                    **context,
                    min_edits=a["min_edits"],
                    ties=a["ties"],
                    orders=len(block),
                    zero=a["zero"],
                    roster_first=a["first"],
                    roster_queries_first=a["queries_first"],
                    roster_chosen=a["chosen"],
                    roster_valid=a["valid"],
                    roster_optimal=a["optimal"],
                    roster_queries=a["queries"],
                    first_valid=sum(r["first_valid"] for r in block),
                    valid=sum(r["valid"] for r in block),
                    optimal=sum(r["optimal"] for r in block),
                    fewest=min(r["queries"] for r in block),
                    typical=median(r["queries"] for r in block),
                    most=max(r["queries"] for r in block),
                )
            )
    return dict(bisect_orders=data, bisect_summary=summary)
