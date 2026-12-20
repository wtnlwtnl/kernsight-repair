"""Shared-coin bounds with a pilot-selected positive radius.

The opposite-order question uses nominal unanimity. The proof is in
docs/priority-proof.md. This computation is *not* on the deployment path.
"""

from __future__ import annotations

from functools import cache
from itertools import groupby
from math import comb

from .range_game import _check, _moves


def count(n: int, k: int, columns: int, preferred: int, grid: int) -> int:
    """Maximize the enlarged error event over predictable response pairs.

    k is required in each nominal column, preferred at one positive
    point, grid anywhere else. A positive claim requires nominal issuance.
    All terminal counts are in units of 1 / (2**n).
    """
    for cutoff in (k, preferred, grid):
        _check(n, cutoff)
    if type(columns) is not int or columns < 1 or preferred > grid or k > grid:
        raise ValueError("Invalid priority design")
    f = n - k
    margin = n // 2 - f

    @cache
    def visit(r, state, point, g, e, strong):
        best = 0
        groups = tuple(len(tuple(group)) for _, group in groupby(state))
        for actions, fl, fr in _moves(groups):
            left = []
            right = []
            for (a, b), z in zip(state, actions, strict=True):
                x, y = int(z in (1, 3)), int(z in (1, 2))
                left.append((a - x, b - x - y))
                right.append((a - y, b - x - y))
            if point is None:
                # Both nominal-success faces give identical children
                # before the favorable-orientation counter is applied.
                u = reduce(r - 1, left, None, g - fl, e - fl, strong)
                v = reduce(r - 1, right, None, g - fr, e - int(fr or not fl), strong)
                best = max(best, u + v)
            else:
                a, b = point
                # A zero-radius failure forces a positive failure.
                for x in range(fl, 2):
                    for y in range(fr, 2):
                        # Of two eligible faces, prefer the one reaching
                        # the point. Either orientation works on equal votes.
                        good_l = not fl and (fr or x <= y)
                        good_r = not fr and not good_l
                        u = reduce(r - 1, left, (a - x, b - x - y), g - fl, e - 1 + good_l, strong)
                        v = reduce(r - 1, right, (a - y, b - x - y), g - fr, e - 1 + good_r, strong)
                        best = max(best, u + v)
            if best == 1 << r:
                break
        return best

    def reduce(r, state, point, g, e, strong):
        # In each pair (a,b), a is the remaining visible failure budget,
        # b the combined failures still needed to falsify the claim.
        if any(a < 0 for a, _ in state):
            return 0
        if min(g, e) < 0:
            g = e = -1
        if e >= r:
            return 1 << r
        strong = strong and all(a == f for a, _ in state)
        keep = []
        for a, b in state:
            other = b - margin - a
            if b <= 2 * min(a, r) or strong and other <= 0:
                return 1 << r
            if b > r + min(a, r) and (not strong or other > r):
                continue
            keep.append((a, b))
        if point is not None:
            a, b = point
            if a < 0 or b > r + min(a, r):
                point = None
            elif b <= 2 * min(a, r):
                return 1 << r
        if not keep and point is None:
            return sum(comb(r, j) for j in range(e + 1))
        return visit(r, tuple(sorted(keep)), point, g, e, strong)

    value = reduce(n, ((f, n),) * columns, (n - preferred, n), n - grid, 2 * (n - grid), True)
    visit.cache_clear()
    return value
