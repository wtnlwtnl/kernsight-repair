"""Sharp first-hit loss and paired fixed-budget contrasts on ternary tables."""

from __future__ import annotations

from typing import NamedTuple

from bounds import union_masks


class Range(NamedTuple):
    low: int
    high: int


def validate(hits, unknown):
    if not hits or len(hits) != len(unknown):
        raise ValueError("nonempty, equally sized rows required")
    if any(min(h, u) < 0 or h & u for h, u in zip(hits, unknown)):
        raise ValueError("inconsistent bits")


def loss(hits, unknown, order, ends=None):
    """Cells in the union missed by stopping at or after the first hit.

    ends[j] is the last index (inclusive) to probe if j is the first hit.
    It may depend on static annotations, not on unresolved probe outcomes.
    Stopping sooner once the entire bundle has been matched preserves loss.
    """
    validate(hits, unknown)
    n = len(hits)
    if sorted(order) != list(range(n)):
        raise ValueError("order is not a permutation")
    if ends is None:
        ends = range(n)
    if len(ends) != n or any(not j <= t < n for j, t in enumerate(ends)):
        raise ValueError("incorrect horizons")
    h = [hits[i] for i in order]
    p = [hits[i] | unknown[i] for i in order]
    # suffix masks enable many different stopping horizons on the same order
    fixed = [0] * (n + 1)
    possible = [0] * (n + 1)
    for j in reversed(range(n)):
        fixed[j] = fixed[j + 1] | h[j]
        possible[j] = possible[j + 1] | p[j]
    low = fixed[0].bit_count()
    high = 0
    for j, t in enumerate(ends):
        if not p[j]:
            continue
        certain_window = union_masks(h[j : t + 1])
        possible_window = union_masks(p[j : t + 1])
        low = min(low, (fixed[t + 1] & ~possible_window).bit_count())
        at_risk = possible[t + 1] & ~certain_window
        # When j has no fixed hit it still needs a witness. A witness must
        # consume a candidate lost cell iff none is available elsewhere.
        debit = int(not h[j] and not (p[j] & ~at_risk))
        high = max(high, at_risk.bit_count() - debit)
        if h[j]:  # a later first hit is impossible
            break
    return Range(low, high)


def contrast(hits, unknown, left, right):
    """Coverage of the left probe set minus the right, same completion."""
    validate(hits, unknown)
    a = set(left)
    b = set(right)
    if not a.union(b) <= set(range(len(hits))):
        raise ValueError("invalid member index")

    def upper(x, y):
        hx = union_masks(hits[i] for i in x)
        hy = union_masks(hits[i] for i in y)
        px = hx | union_masks(unknown[i] for i in x - y)
        winners = px & ~hy
        forced_losses = hy & ~(hx | union_masks(unknown[i] for i in x))
        return winners.bit_count() - forced_losses.bit_count()

    return Range(-upper(b, a), upper(a, b))


def horizons(order, tiers, rule):
    if rule == "first":
        return list(range(len(order)))
    if rule == "one_more":
        return [min(j + 1, len(order) - 1) for j in range(len(order))]
    if rule != "tier":
        raise ValueError("unknown horizon")
    ends = list(range(len(order)))
    for j in range(len(ends) - 2, -1, -1):
        if tiers[order[j]] == tiers[order[j + 1]]:
            ends[j] = ends[j + 1]
    return ends
