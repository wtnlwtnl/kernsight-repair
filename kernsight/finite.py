"""Exact decision distributions on a finite workload population.

This module ignores behavior and alarms. It has neither a timing generator
nor a notion of time-series independence beyond its explicit sampling law.
Counts use Python integers throughout. See docs/workloads.md.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations_with_replacement

from .pilot import PILOT, REQUIRED

RULES = ("joint", "pass", "separate")
OUTCOMES = ("minimal", "excess", "insufficient", "abstain", "low_joint", "executions")
HORIZON = 13
MAX_MISSES = HORIZON - REQUIRED[HORIZON]


@dataclass(frozen=True)
class Law:
    """Denominator n**13. cost is the scaled expected number of fresh draws."""

    accepts: int
    cost: int


@lru_cache(maxsize=16384)
def propagate(masses: tuple[int, ...]) -> Law:
    """Frequency of patterns of violated conditions indexed by bit mask.

    For the separate rule, for instance, 5 (binary 101) denotes failure
    of conditions 0 and 2 in the same block. No independence within a draw.
    """
    if (
        len(masses) not in (2, 8)
        or any(type(z) is not int or z < 0 for z in masses)
        or not sum(masses)
    ):
        raise ValueError("Expected one or three binary conditions")
    choices = [
        (tuple((m >> i) & 1 for i in range(len(masses).bit_length() - 1)), k)
        for m, k in enumerate(masses)
        if k
    ]
    n = sum(masses)
    weights = {tuple(0 for _ in choices[0][0]): 1}
    draws = 0
    for step in range(HORIZON):
        # Each length-step prefix has n**(13-step) possible completions.
        draws += sum(weights.values()) * n ** (HORIZON - step)
        following = {}
        for history, ways in weights.items():
            for miss, count in choices:
                state = tuple(a + b for a, b in zip(history, miss, strict=True))
                if max(state) <= MAX_MISSES:
                    following[state] = following.get(state, 0) + ways * count
        weights = following
    return Law(sum(weights.values()), draws)


def pilot_choices(hist: tuple[tuple[int, int], ...], count: int):
    """All ordered triples of workloads, grouped only by observable outcome."""
    if PILOT != 3:
        raise ValueError("Pilot changed")
    visits = [0] * (count + 1)
    for (a, x), (b, y), (c, z) in combinations_with_replacement(hist, 3):
        total = (a & b) | (a & c) | (b & c)
        first = (total & -total).bit_length()
        multiplier = 1 if a == b == c else (3 if a == b or b == c else 6)
        visits[first] += x * y * z * multiplier
    if sum(visits) != sum(freq for _, freq in hist) ** 3:
        raise ValueError("Inconsistent selection counts")
    return visits


def pairs(d):
    if d == 2:
        return ((0, 1),)
    if d == 3:
        return ((0, 1), (0, 2), (1, 2))
    raise ValueError("Need a two- or three-dimensional face")


def conjunction(ballot, d):
    """Drop a pair when either singleton qualifies on this workload."""
    result = ballot
    for j, (a, b) in enumerate(pairs(d), d):
        if ((1 << a) | (1 << b)) & ballot:
            result &= ~(1 << j)
    return result


def selection(frequencies, d):
    """Separate and pass select identically when every pilot arm is valid.

    Both choose the first single with two hits. If none qualifies, each
    single already has two misses. Then separate's two subset conditions
    are automatic in the pilot (but not in confirmation).
    """
    votes = Counter()
    for ballot, freq in frequencies:
        votes[conjunction(ballot, d)] += freq
    k = d + len(pairs(d))
    direct = pilot_choices(frequencies, k)
    joint = pilot_choices(tuple(sorted(votes.items())), k)
    return {"joint": joint, "separate": direct, "pass": direct}


def law(frequencies, d, j):
    n = sum(t[1] for t in frequencies)
    passed = sum(w for v, w in frequencies if v & (1 << j))
    yes = propagate((passed, n - passed))
    if j < d:
        return {k: yes for k in RULES}, passed
    a, b = pairs(d)[j - d]
    faults = [0] * 8
    for value, freq in frequencies:
        miss = int(not value & (1 << j))
        code = miss + 2 * ((value >> a) & 1) + 4 * ((value >> b) & 1)
        faults[code] += freq
    return {
        "joint": propagate((faults[0], n - faults[0])),
        "pass": yes,
        "separate": propagate(tuple(faults)),
    }, faults[0]


@lru_cache(maxsize=48000)
def expectation(ballots: tuple[int, ...], d: int):
    """Exact policy numerators over n**16 ordered draws, in OUTCOMES order.

    Each integer encodes target hits in rank order of singletons then
    pairs. For three ranked slots the bits are A B C AB AC BC, low to high.
    """
    n = len(ballots)
    k = d + len(pairs(d))
    if not ballots or any(type(x) is not int or x < 0 or x >= 1 << k for x in ballots):
        raise ValueError("Invalid population of timing ballots")
    freq = tuple(sorted(Counter(ballots).items()))
    nominations = selection(freq, d)
    ok = [2 * sum(w for mask, w in freq if mask & (1 << j)) > n for j in range(k)]
    scale = n ** (PILOT + HORIZON)
    totals = {key: [0, 0, 0, scale, 0, scale * PILOT * (1 + k)] for key in RULES}
    for j in range(k):
        if not any(t[j + 1] for t in nominations.values()):
            continue
        smaller = j >= d and any(ok[u] for u in pairs(d)[j - d])
        outcome = 2 if not ok[j] else int(smaller)
        laws, support = law(freq, d, j)
        for key, s in totals.items():
            weight = nominations[key][j + 1]
            keep = weight * laws[key].accepts
            size = 2 if key == "pass" or j < d else 4
            s[outcome] += keep
            s[3] -= keep
            s[4] += keep * (2 * support <= n)
            s[5] += weight * laws[key].cost * size
    if totals["joint"][4] * 8192 > 378 * scale:
        raise ValueError("Per-trigger null bound violated under uniform sampling")
    if any(sum(t[:4]) != scale or min(t) < 0 or t[5] > 73 * scale for t in totals.values()):
        raise ValueError("Invalid decision mass")
    return tuple(tuple(t) for t in totals.values())
