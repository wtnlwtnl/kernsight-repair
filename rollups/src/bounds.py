"""Sharp finite-table bounds for extra matches beyond any single member.

Bit j of hits[i] is a confirmed match; bit j of unknown[i] is unobserved.
No independence, monotonic code effects or missing-at-random model is used.
"""

from __future__ import annotations

from collections import Counter, deque
from functools import reduce
from operator import or_
from typing import NamedTuple


class Bounds(NamedTuple):
    covered_low: int
    covered_high: int
    gain_low: int
    gain_high: int


def union_masks(masks):
    return reduce(or_, masks, 0)


def assign(groups, loads, ceiling):
    """Check a capacitated bipartite assignment, aggregating equal neighborhoods."""
    if any(c > ceiling for c in loads):
        return False
    wanted = sum(groups.values())
    if not wanted:
        return True
    offset = len(groups) + 1
    target = offset + len(loads)
    adj = [[] for _ in range(target + 1)]
    remaining = {}

    def add(u, v, n):
        adj[u].append(v)
        adj[v].append(u)
        remaining[u, v] = n
        remaining[v, u] = 0

    for j, (mask, num) in enumerate(sorted(groups.items()), 1):
        add(0, j, num)
        for i in range(len(loads)):
            if mask >> i & 1:
                add(j, offset + i, num)
    for i, num in enumerate(loads):
        add(offset + i, target, ceiling - num)

    # Integral augmenting paths. A residual reverse arc can reassign a cell.
    while wanted:
        parent = [-1] * (target + 1)
        parent[0] = 0
        queue = deque([0])
        while queue and parent[target] == -1:
            u = queue.popleft()
            for v in adj[u]:
                if parent[v] == -1 and remaining[u, v]:
                    parent[v] = u
                    queue.append(v)
        if parent[target] == -1:
            return False
        count = wanted
        j = target
        while j:
            count = min(count, remaining[parent[j], j])
            j = parent[j]
        j = target
        while j:
            remaining[parent[j], j] -= count
            remaining[j, parent[j]] += count
            j = parent[j]
        wanted -= count
    return True


def gain_bounds(hits, unknown):
    if not hits or len(hits) != len(unknown):
        raise ValueError("nonempty equally sized member lists required")
    if any(min(h, u) < 0 or h & u for h, u in zip(hits, unknown)):
        raise ValueError("inconsistent row")
    fixed = union_masks(hits)
    feasible = fixed | union_masks(unknown)
    lo = fixed.bit_count()
    hi = feasible.bit_count()
    floor = lo - max(((h | u) & fixed).bit_count() for h, u in zip(hits, unknown))

    undetermined = feasible ^ fixed
    groups = Counter()
    while undetermined:
        bit = undetermined & -undetermined
        mask = sum(1 << i for i, u in enumerate(unknown) if u & bit)
        groups[mask] += 1
        undetermined ^= bit

    loads = [h.bit_count() for h in hits]
    # Each newly reachable cell needs just one assignee. Unavoidable
    # duplicate hits on previously covered cells also consume capacity.
    limit = (sum(loads) + sum(groups.values()) + len(loads) - 1) // len(loads)
    left = max(max(loads), limit)
    right = max(loads) + sum(groups.values())
    while left < right:
        mid = (left + right) // 2
        if assign(groups, loads, mid):
            right = mid
        else:
            left = mid + 1
    return Bounds(lo, hi, floor, hi - left)
