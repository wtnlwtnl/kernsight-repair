"""Finite timing predicates under perfect information, distinct from noisy confirmation."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations


@dataclass(frozen=True)
class Search:
    selected: int
    queries: tuple[int, ...]


def parts(remaining, k):
    if not 2 <= k <= len(remaining):
        raise ValueError("Need nonempty contiguous parts")
    size, extra = divmod(len(remaining), k)
    cursor = 0
    for i in range(k):
        length = size + int(i < extra)
        yield sum(remaining[cursor : cursor + length])
        cursor += length


def ddmin(order, test):
    """Zeller and Hildebrandt (TSE 2002), adapted so a target hit is interesting.

    A failed starting predicate yields no reduction. No selection among
    failing search starts is attributed to the original algorithm.
    """
    current = sum(order)
    if not test(current):
        return 0
    n = 2
    while current.bit_count() > 1:
        remaining = tuple(m for m in order if m & current)
        chunks = tuple(parts(remaining, n))
        take = next((m for m in chunks if test(m)), 0)
        if take:
            current, n = take, 2
            continue
        drop = next((m for m in chunks if test(current ^ m)), 0)
        if drop:
            current ^= drop
            n = max(n - 1, 2)
            continue
        if n == len(remaining):
            break
        n = min(2 * n, len(remaining))
    return current


def delete(order, test):
    current = sum(order)
    if not test(current):
        return 0
    while current.bit_count() > 1:
        drop = next((m for m in order if m & current and test(current ^ m)), 0)
        if not drop:
            break
        current ^= drop
    return current


def smallest(order, test):
    for k in range(1, len(order) + 1):
        for merged in combinations(order, k):
            if test(m := sum(merged)):
                return m
    return 0


def search(rule, order, predicate):
    """Predeclare one bit per factor and memoize the exact oracle."""
    if (
        not order
        or any(type(k) is not int or k <= 0 or k.bit_count() != 1 for k in order)
        or len(set(order)) != len(order)
    ):
        raise ValueError("Pass distinct single-bit changes in priority order")
    visits = {}

    def ask(mask):
        if not mask:
            return False
        if mask not in visits:
            outcome = predicate(mask)
            if type(outcome) is not bool:
                raise ValueError("Need a complete deterministic predicate")
            visits[mask] = outcome
        return visits[mask]

    chosen = {"ddmin": ddmin, "delete": delete, "size": smallest}[rule](order, ask)
    return Search(chosen, tuple(visits))
