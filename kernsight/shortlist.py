"""Alternatives to breadth-first search on the same pilot. See docs/search.md."""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from fractions import Fraction

from . import pilot, reduction

ORDERS = ("size", "size_reverse", "physical")
RULES = (
    *ORDERS,
    "ddmin",
    "ddmin_reverse",
    "delete",
    "delete_reverse",
    "pairs",
    "fallback",
    "fastest",
)


@dataclass(frozen=True)
class Result:
    choice: pilot.Nominee
    queries: tuple[int, ...]

    @property
    def sequential_pilot(self):
        """Information cost only. Changing the measurement order may affect timings."""
        return (1 + len(self.queries)) * pilot.PILOT


def propose(method, rows, target, ranking, rule):
    if method not in RULES or len(ranking) != 3 or rule not in ("pass", "separate"):
        raise ValueError("Expected a known search and confirmation rule on three slots")
    rank = tuple(ranking)
    if method.endswith("_reverse"):
        rank = rank[::-1]
    if method == "physical":
        rank = tuple(sorted(rank))
    ordered = pilot.family(rank)
    singles = ordered[:3]
    full = sum(singles)
    wide = method not in (*ORDERS, "pairs", "fastest")
    arms = (0, *ordered, full) if wide else (0, *ordered)
    if max(rank) >= len(target.limits):
        raise ValueError("Rank outside the timing contract")
    tokens = frozenset(b.token for b in rows)
    if len(rows) != pilot.PILOT or len(tokens) != pilot.PILOT:
        raise ValueError("Require three distinct pilot requests")
    sample = tuple(b.restrict(arms) for b in rows)
    counts = {}
    invalid = []
    # The traditional predicate is a hit, even if another subset would hit too.
    # Treat a behavioral loss as an ineligible arm, never as a confirmed miss.
    observation = rule if method in ORDERS else "pass"

    def success(m):
        if m not in counts:
            outcomes = [b.witness(m, target, observation) for b in sample]
            counts[m] = tuple(sum(x) for x in zip(*outcomes, strict=True))
            if not all(b.valid[m] for b in sample):
                invalid.append(m)
        return m not in invalid and min(counts[m]) >= 2

    def pairs_first():
        for pair in ordered[3:]:
            slots = tuple(k for k in singles if k & pair)
            ans = reduction.search("ddmin", slots, success)
            if ans.selected:
                return ans.selected
        return next((m for m in singles if success(m)), 0)

    if method in ORDERS:
        selected = next((m for m in ordered if success(m)), 0)
    elif method == "fastest":

        def gain(m):
            return statistics.median(
                1 - Fraction(sum(b.elapsed[m]), sum(b.elapsed[0])) for b in sample
            )

        selected = max((m for m in ordered if success(m)), key=gain, default=0)
    elif method == "pairs":
        selected = pairs_first()
    else:
        mode = "ddmin" if method == "fallback" else method.removesuffix("_reverse")
        selected = reduction.search(mode, singles, success).selected
        if selected == full:
            selected = 0
        if method == "fallback" and not selected:
            selected = pairs_first()
    if selected and selected not in ordered:
        raise ValueError("Invalid nomination")
    return Result(
        pilot.Nominee(
            selected, tokens, target, rule, len(arms) * pilot.PILOT, rank, 2, counts, tuple(invalid)
        ),
        tuple(counts),
    )
