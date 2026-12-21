"""Attained bounds on a decision over a box of repeated instruction counts."""

from collections import defaultdict
from dataclasses import replace
from math import inf

from decisions import best, passing, thresholds
from placebo import null_case
from records import check
from transport import MARGINS


def extreme_sets(menu, targets, eligible, gains, allow, caps):
    """A reference has one value per input and is shared by all choices.

    On each input lower every non-reference and raise its reference. Every
    possible pass for this input then holds simultaneously, self-comparisons
    included. The opposite extremes simultaneously realize all possible
    failures. See controls/STABILITY.md.
    """
    check(set(caps) == set(targets) | set(gains) and min(caps.values()) >= 0, "incompatible caps")
    masks = []
    solutions = []
    edits = menu.edits(allow)
    for method in ("favorable", "observed", "range"):
        excess = menu.excesses(targets, gains, method=method, replace=allow)
        passes = passing(excess, eligible, caps)
        masks.append(passes)
        solutions.append(best(passes, edits))
    possible, central, certain = masks
    low, mid, high = solutions
    check(certain <= central <= possible, "invalid interval")
    uniform = certain.intersection(low.ties)
    a, b, c = [inf if r.size is None else r.size for r in solutions]
    check(a <= b <= c and (a == c < inf) == bool(uniform), "edit bound")
    check(uniform <= set(mid.ties) & set(high.ties), "inconsistent optimum")
    return masks, solutions, uniform


def report(menu, targets, eligible, gains, allow, caps):
    masks, solutions, uniform = extreme_sets(menu, targets, eligible, gains, allow, caps)
    record = {}
    for name, solution, mask in zip(("low", "median", "high"), solutions, masks, strict=True):
        record[name] = solution.size if mask else "none"
        record[name + "_ties"] = " ".join(solution.ties)
        record[name + "_pass"] = len(mask)
        record[name + "_states"] = " ".join(sorted(mask))
    record["always_optimal"] = " ".join(sorted(uniform))
    record["status"] = "infeasible" if not masks[0] else "stable" if uniform else "variable"
    return record


def analyze(menu, targets, conditions, benchmark, *, transferred=None, rebuild=None):
    """Full scope, replace W throughout, then each name excluded on its own."""
    keys = set(targets) | {k for _, _, gains, _ in conditions for k in gains}
    check(keys == set(benchmark) and targets, "workload coverage")
    scenarios = [("original", "", menu)]
    if rebuild is not None:
        check(rebuild.keys() == menu.values[menu.whole].keys(), "incomplete rebuild")
        alternative = replace(menu, values=menu.values | {menu.whole: rebuild})
        scenarios.append(("rebuild", "", alternative))
    scenarios.extend(("omit", b, menu) for b in sorted(set(benchmark.values())))
    for kind, omission, current in scenarios:
        kept = tuple(k for k in targets if benchmark[k] != omission)
        if not kept:
            continue
        for name, passed, gains, allow in conditions:
            protected = tuple(k for k in gains if benchmark[k] != omission)
            # Omitting a gain-only input changes nothing for cost-only questions.
            if kind == "omit" and len(kept) == len(targets) and protected == gains:
                continue
            for pct, caps in thresholds(kept, protected, transferred):
                yield dict(
                    variation=kind,
                    omitted=omission,
                    condition=name,
                    tolerance=pct,
                    targets=len(kept),
                    gains=len(protected),
                    **report(current, kept, passed, protected, allow, caps),
                )


def checks(measurements):
    """Same-binary diagnostic, including the separate whole rebuild.

    Use only ordering-invariant summaries. The source tables store the
    three sorted counts and may randomize the order of repeat numbers.
    """
    group = defaultdict(list)
    tags = set()
    for r in measurements:
        mode = r.get("mode", "single")
        name = r.get("input", r.get("cell"))
        tag = mode, name, r["state"]
        check(name is not None and tag not in tags, "duplicate or missing repeat")
        tags.add(tag)
        y = r["low"], r["mid"], r["high"]
        check(sorted(y) == list(y), "unsorted counts")
        group[mode, name].append(y)
    for (mode, k), triples in group.items():
        for margin in MARGINS:
            flags = [null_case(t, margin) for t in triples]
            yield dict(
                mode=mode,
                input=k,
                bp=margin,
                triples=len(triples),
                any_both=sum(a["any_both"] for a in flags),
                single_out_of_all=sum(a["single_out_of_6"] for a in flags),
                both_out_of_all=sum(a["both_out_of_6"] for a in flags),
                assignments=6 * len(triples),
            )
