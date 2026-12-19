"""Exact outcome laws for finite workload populations with iid draws.

Rows are workloads. Cells are integer levels or first failing gains in bp.
Selection must be frozen before the draws counted in this module.
"""

from __future__ import annotations

import itertools

from . import family_exact, ranges


def encode_column(column, threshold):
    return sum(1 << j for j, value in enumerate(column) if value >= threshold)


def supported(required, size):
    return all(2 * v.bit_count() > size for v in required)


def pass_at(columns, level, size, plan):
    """Count ordered words supporting the population claim at one specified level."""
    votes = frozenset(encode_column(c, level) for c in columns)
    return family_exact.mass(votes, size, plan), supported(votes, size)


def anchored(levels, plan):
    """The probability of any overstatement is the probability at the first false level."""
    size = len(levels)
    if not size or not levels[0]:
        raise ValueError("Provide at least one observed workload")
    columns = tuple(zip(*levels, strict=True))
    truth = min(ranges.kth(c, size // 2 + 1) for c in columns)
    over = 0
    if truth < ranges.LAST:
        over, correct = pass_at(columns, truth + 1, size, plan)
        if correct:
            raise ValueError("Invalid upper endpoint")
    return truth, over


def free(margins, plan):
    """Count exact masses of any interval, any error, and the total interval length."""
    size = len(margins)
    if not size or not margins[0]:
        raise ValueError("Provide at least one observed workload")
    columns = tuple(zip(*margins, strict=True))
    breaks = sorted({0, ranges.SCALE, *(u for c in columns for u in c)})
    if breaks[0] < 0 or breaks[-1] != ranges.SCALE:
        raise ValueError("Invalid threshold")
    everyone = (1 << size) - 1
    word_count = size**plan.n
    previous = None
    previous_bad = None
    retained = wrong = mass_length = 0
    for lower, upper in itertools.pairwise(breaks):
        passing = encode_column(columns[0], lower + 1)
        if not passing:
            break
        misses = tuple(everyone ^ encode_column(col, lower + 1) for col in columns[1:])
        required = frozenset((passing, *misses))
        weight = family_exact.mass(required, size, plan)
        mass_length += weight * (upper - lower)
        if not weight:
            continue
        # On any ordered sublist a nonempty interval has a single start.
        duplicate = (
            family_exact.mass(required | previous, size, plan) if previous is not None else 0
        )
        retained += weight - duplicate
        previous = required
        if not supported(required, size):
            duplicate = (
                family_exact.mass(required | previous_bad, size, plan)
                if previous_bad is not None
                else 0
            )
            wrong += weight - duplicate
            previous_bad = required
    if (
        not 0 <= wrong <= retained <= word_count
        or not retained <= mass_length <= retained * ranges.SCALE
    ):
        raise ValueError("Invalid interval law")
    return retained, wrong, mass_length
