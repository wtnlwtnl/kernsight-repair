"""Exact finite law for the first accepted set in a simultaneous family test.

A bit in a row represents a named workload. Candidate decisions on the same
workload can be arbitrarily dependent. Inclusion-exclusion removes earlier
decisions. A capped dynamic program counts intersections. See docs/family.md.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations

from . import finite, simultaneous


@lru_cache(maxsize=16384)
def paths(plan, dimension, histogram):
    """Count length-n words with at most n-k failures along every coordinate."""
    limit = plan.n - plan.k
    zero = 0
    nonzero = []
    for mask, weight in histogram:
        if not mask:
            zero = weight
        else:
            nonzero.append((tuple(int(bool(mask & (1 << i))) for i in range(dimension)), weight))
    if not zero and limit * dimension < plan.n:
        return 0
    # Enumerate the positions carrying nonzero failures, then fill everything
    # else with all-success ballots. This is cheap at high thresholds.
    total = zero**plan.n
    alive = {(0,) * dimension: 1}
    for step in range(1, min(plan.n, dimension * limit) + 1):
        following = defaultdict(int)
        for h, z in alive.items():
            for delta, freq in nonzero:
                updated = tuple(a + b for a, b in zip(h, delta, strict=True))
                if max(updated) <= limit:
                    following[updated] += z * freq
        if not following:
            break
        total += math.comb(plan.n, step) * sum(following.values()) * zero ** (plan.n - step)
        alive = following
    return total


@lru_cache(maxsize=131072)
def mass(required, size, plan):
    """Joint upper tail for an arbitrary collection of elementary conditions."""
    if plan.k * 2 <= plan.n:
        raise ValueError("The disjointness shortcut requires a strict majority")
    if 0 in required:
        return 0
    if not required:
        return size**plan.n
    group = tuple(sorted(set(required)))
    if any(not (a & b) for a, b in combinations(group, 2)):
        return 0
    active = [a for a in group if not any((a & b) == b and a != b for b in group)]
    if len(active) == 1:
        v = active[0].bit_count()
        return sum(
            math.comb(plan.n, i) * v**i * (size - v) ** (plan.n - i)
            for i in range(plan.k, plan.n + 1)
        )
    observations = Counter(
        sum(1 << j for j, t in enumerate(active) if not t & (1 << w)) for w in range(size)
    )
    return paths(plan, len(active), tuple(sorted(observations.items())))


def ordered(tests, witnesses, size, plan):
    """For each action, how many paths select it first, also meeting the higher claim?"""
    accepted = []
    matched = []
    prior = {frozenset(): 1}
    for requirements, strong in zip(tests, witnesses, strict=True):
        count = bonus = 0
        next_terms = Counter(prior)
        for r, sign in prior.items():
            current = r | requirements
            amount = mass(current, size, plan)
            if not amount:
                continue
            count += amount * sign
            bonus += mass(current | {strong}, size, plan) * sign if strong is not None else 0
            next_terms[current] -= sign
        prior = {k: v for k, v in next_terms.items() if v}
        if not 0 <= bonus <= count:
            raise ValueError("Invalid nested counts")
        accepted.append(count)
        matched.append(bonus)
    remainder = sum(c * mass(r, size, plan) for r, c in prior.items())
    if sum(accepted) + remainder != size**plan.n or remainder < 0:
        raise ValueError("Inconsistent partition of all draws")
    return accepted, matched


def specification(ballots, d, mode):
    n = len(ballots)
    pairs = finite.pairs(d)
    hit = [
        sum(1 << i for i, c in enumerate(ballots) if c & (1 << j)) for j in range(d + len(pairs))
    ]
    domain = (1 << n) - 1
    sets = []
    witnesses = []
    facts = []
    if mode not in ("pass", "joint", "levels"):
        raise ValueError("Invalid endpoint")
    for j, mask in enumerate(hit):
        subsets = [] if j < d else [hit[i] for i in pairs[j - d]]
        failures = [domain ^ m for m in subsets]
        joint = mask
        for failure in failures:
            joint &= failure
        conditions = (
            [joint] if mode == "joint" else ([mask] if mode == "pass" else [mask, *failures])
        )
        sets.append(frozenset(conditions))
        witnesses.append(joint if mode == "levels" else None)
        facts.append(
            (
                2 * mask.bit_count() > n,
                any(2 * z.bit_count() > n for z in subsets),
                all(2 * z.bit_count() > n for z in failures),
                2 * joint.bit_count() > n,
            )
        )
    return sets, witnesses, facts


def counts(ballots, d, mode, plan=None):
    """Return integer counts over exact ordered samples. All actions have valid output here."""
    if not ballots or any(
        type(v) is not int or not 0 <= v < (1 << (d * (d + 1) // 2)) for v in ballots
    ):
        raise ValueError("Unknown workload votes")
    plan = plan or simultaneous.design(d)
    size = len(ballots)
    sets, witnesses, facts = specification(ballots, d, mode)
    selected, strong = ordered(sets, witnesses, size, plan)
    scale = size**plan.n
    out = dict.fromkeys(("minimal", "overreach", "late", "overstated", "matched", "abstain"), 0)
    for x, y, (feasible, extra, separate, joint) in zip(selected, strong, facts, strict=True):
        out["minimal" if feasible and not extra else ("overreach" if feasible else "late")] += x
        if mode == "levels":
            out["overstated"] += x if not (feasible and separate) else (0 if joint else y)
            out["matched"] += y
        elif mode == "joint":
            out["overstated"] += x if not joint else 0
            out["matched"] += x
        elif not feasible:
            out["overstated"] += x
    out["abstain"] = scale - sum(selected)
    if sum(out[k] for k in ("minimal", "overreach", "late", "abstain")) != scale:
        raise ValueError("Incomplete decision distribution")
    return out, any(f[0] for f in facts)
