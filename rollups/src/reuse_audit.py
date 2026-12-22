"""Audit all possible inspection sets with a counting check independent of the decision tool.

No policy code, assumed ordering or reuse of a minimum certificate from another task.
"""

from __future__ import annotations

from collections import Counter
from functools import lru_cache
from itertools import combinations
from math import comb

from records import ROOT, Reader, check, rows
from score import write


@lru_cache(None)
def partial_binomial(total, limit):
    return sum(comb(total, n) for n in range(min(total, limit) + 1))


def checker(primary, target, hits, limits):
    """Cache inclusion-exclusion terms using actual key identities."""
    for m, matched in hits.items():
        a, b = limits[m]
        check(
            matched <= target and len(matched & primary) <= a and len(matched - primary) <= b,
            "unexpected match or undercount",
        )
    support = {
        m: (primary if a else frozenset()) | (target - primary if b else frozenset())
        for m, (a, b) in limits.items()
    }

    @lru_cache(None)
    def coefficients(shown):
        # Inclusion-exclusion for the number of sets outside every shown row.
        terms = Counter({target: 1})
        for row in shown:
            for term, k in list(terms.items()):
                terms[term & row] -= k
        return [(len(t & primary), len(t - primary), v) for t, v in terms.items() if v]

    @lru_cache(None)
    def escapes(shown, cap):
        a, b = cap
        count = sum(
            v * partial_binomial(x, a) * partial_binomial(y, b) for x, y, v in coefficients(shown)
        )
        check(count >= 0, "negative set count")
        return count > 0

    def valid(opened):
        left = limits.keys() - opened
        seen = frozenset(hits[m] for m in opened if hits[m])
        if not seen:
            # With nothing shown, try every pair of distinct members and singletons.
            return not any(
                support[i] and support[j] and len(support[i] | support[j]) >= 2
                for i, j in combinations(left, 2)
            )
        return all(not escapes(seen, limits[m]) for m in left)

    return valid


def enumerate_event(reader, event, summary, record):
    target = frozenset(event.flags())
    primary = frozenset(k for k in target if event.cells[k]["category"] == "primary")
    bounds = {}
    hits = {}
    for i, choice in enumerate(event.meta):
        m = choice.number
        r = summary.pop((event.pr, m))
        check(
            r["base"] == event.row["base"] and r["version"] == reader.members[event.pr][m]["version"],
            "header version",
        )
        bounds[m] = (
            (int(r["primary"]), int(r["secondary"]))
            if r["status"] in ("counts", "none")
            else (len(target), len(target))
        )
        hits[m] = frozenset(k for k in target if event.observed(i, k).hit())
    decide = checker(primary, target, hits, bounds)
    active = [m for m, c in bounds.items() if sum(c)]
    check(len(active) == int(record["nonzero"]), "positive summaries")
    trials = good = 0
    sizes = Counter()
    for k in range(len(active) + 1):
        for shown in combinations(active, k):
            trials += 1
            if decide(set(shown)):
                good += 1
                sizes[k] += 1
    check(trials == 2 ** len(active) and good and min(sizes) == int(record["minimum"]), "minimum")
    for mode in ("minimum", "staged", "total", "union_first", "after_sign", "pairs", "one_cover"):
        chosen = list(map(int, record[mode + "_rows"].split()))
        check(
            len(set(chosen)) == len(chosen) == int(record[mode])
            and set(chosen) <= hits.keys()
            and decide(set(chosen)),
            "insufficient certificate",
        )
    return dict(
        window=record["window"],
        event=event.pr,
        menus=trials,
        valid=good,
        minimum=min(sizes),
        ties=sizes[min(sizes)],
        maxima=len({h for h in hits.values() if h and not any(h < g for g in hits.values())}),
    )


def main():
    summary = {(int(r["event"]), int(r["member"])): r for r in rows(ROOT / "context/display.csv")}
    panels = {int(r["event"]): r for r in rows(ROOT / "results/reuse_panels.csv")}
    out = []
    for base in (ROOT, ROOT / "later"):
        reader = Reader(base / "archive")
        for event in reader.cohort():
            if event.pr in panels:
                r = panels.pop(event.pr)
                out.append(enumerate_event(reader, event, summary, r))
                check(out[-1]["maxima"] == int(r["maximal"]), "different maximal families")
    check(not summary and not panels and len(out) == 79, "incomplete minimum audit")
    write(ROOT / "results/reuse_audit.csv", out)
    print("Inspected", sum(r["menus"] for r in out), "sets across", len(out), "panels")


if __name__ == "__main__":
    main()
