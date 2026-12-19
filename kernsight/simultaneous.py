"""Simultaneous statistical controls for the split confirmation study."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from math import comb

from . import grades, pilot


@lru_cache(maxsize=4)
def design(dimension, corrected=True):
    if type(dimension) is not int or dimension not in (2, 3) or type(corrected) is not bool:
        raise ValueError("Select two or three slots and a correction")
    width = dimension * (dimension + 1) // 2
    multiplicity = width if corrected else 1
    choices = []
    for n in range(5, 80 // (1 + width) + 1):
        numer = 0
        k = n + 1
        for r in range(n, -1, -1):
            numer += comb(n, r)
            if 20 * multiplicity * numer > 2**n:
                break
            k = r
        if k <= n:
            choices.append(grades.Design(n, k))
    return max(choices, key=lambda s: (s.tail(Fraction(4, 5)), -s.n))


@dataclass(frozen=True)
class Pick:
    mask: int
    claim: grades.Level
    executions: int


def decide(rows, target, ranking, mode="levels", corrected=True):
    """Can inspect all action results, since testing accounts for every candidate."""
    plan = design(len(ranking), corrected)
    arms = pilot.family(ranking)
    if len(rows) != plan.n or len({row.token for row in rows}) != plan.n:
        raise ValueError("A complete set of distinct matched requests is required")
    blocks = [row.restrict((0, *arms)) for row in rows]
    if mode not in grades.PURPOSE:
        raise ValueError("Unknown family endpoint")
    cost = plan.n * (1 + len(arms))
    required = grades.Level.RESTORE if mode == "pass" else grades.Level.MINIMAL
    for m in arms:
        if not all(block.valid[m] for block in blocks):
            continue
        events = [block.witness(m, target, "separate") for block in blocks]
        hits, *misses = map(sum, zip(*events, strict=True))
        joint = sum(map(all, events))
        label = grades.decision(mode, hits, misses, joint, plan.k)
        if label >= required:
            return Pick(m, label, cost)
    return Pick(0, grades.Level.NONE, cost)


def fair_null(dimension, corrected):
    design0 = design(dimension, corrected)
    tail = design0.tail(Fraction(1, 2))
    size = dimension * (dimension + 1) // 2
    return {
        "threshold": [design0.k, design0.n],
        "per_action": float(tail),
        "power": float(design0.tail(Fraction(4, 5))),
        "bound": float(tail * size),
        "any_pass": float(1 - (1 - tail) ** size),
        "any_singleton": float(1 - (1 - tail) ** dimension),
    }
