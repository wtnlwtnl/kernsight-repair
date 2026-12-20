"""Minimum three-request coverage from predicted stage equivalence classes.

For width at most five there are at most fifteen versions besides
the installation. A caller supplies stage labels for *all* those
versions without timing them. See docs/plan-pilot.md. Never turn
predictions into confirmation votes.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from . import minimal, pilot
from . import stage_pilot as sp


@lru_cache(maxsize=16)
def _weights(n):
    if not 1 <= n <= 15:
        raise ValueError("Expected 1 to 15 non-control versions")
    w = np.fromiter((m.bit_count() for m in range(1 << n)), np.int32)
    w.flags.writeable = False
    return w


@lru_cache(maxsize=16384)
def _solve(n, constraints):
    """Exact with lexical ties on two minimal rows and one optimal extension.

    A constraint (m,k) means select at least k distinct bits from m.
    The control was already subtracted. Feasibility is upward closed.
    """
    w = _weights(n)
    full = (1 << n) - 1
    indices = np.arange(1 << n, dtype=np.int32)
    possible = np.ones(1 << n, dtype=np.bool_)
    for m, k in constraints:
        if not 0 < m <= full or not 1 <= k <= m.bit_count():
            raise ValueError("Invalid coverage requirement")
        possible &= w[indices & m] >= k
    least = possible.copy()
    # Lexicographic comparison by (size, binary mask) in one machine word.
    f = np.where(possible, (w << n) + indices, (n + 1) << n)
    for i in range(n):
        size = 1 << i
        halves = f.reshape(-1, 2, size)
        np.minimum(halves[:, 0], halves[:, 1], out=halves[:, 0])
        least.reshape(-1, 2, size)[:, 1] &= ~possible.reshape(-1, 2, size)[:, 0]
    cores = indices[least]
    best = None
    for i, first in enumerate(cores):
        # Commutativity and lexical ties permit skipping second < first.
        second = cores[i:]
        third = f[full ^ (first | second)]
        cost = w[first] + w[second] + (third >> n)
        at = int(cost.argmin())
        if best is None or cost[at] < best[0]:
            best = int(cost[at]), int(first), int(second[at]), int(third[at] & full)
    return best


def _requirements(columns, d):
    required = {}
    for column in columns:
        groups = defaultdict(int)
        for i, key in enumerate(column):
            groups[key] |= 1 << i
        for c in groups.values():
            # 0 is always measured. Each other bit represents one version.
            need = min(d, c.bit_count()) - (c & 1)
            if need:
                m = c >> 1
                required[m] = max(required.get(m, 0), need)
    return tuple(sorted(required.items()))


def _pad(rows, n, limit):
    """Execute at least once per arm, then spend remaining calls by exposure."""
    count = sum(m.bit_count() for m in rows) + 3
    if not count <= limit <= 3 * (n + 1):
        raise ValueError("Invalid pilot budget")
    result = list(rows)
    while count < limit:
        _, _, b, r = min(
            (sum(1 for x in result if (x >> j) & 1), m.bit_count(), j, i)
            for i, m in enumerate(result)
            for j in range(n)
            if not (m >> j) & 1
        )
        result[r] |= 1 << b
        count += 1
    return tuple(result)


@dataclass(frozen=True)
class Design:
    rank: tuple[int, ...]
    columns: tuple[tuple[Hashable, ...], ...]
    depth: int
    minimum: int
    rows: tuple[tuple[int, ...], ...]

    @property
    def versions(self):
        return (0, *pilot.family(self.rank))

    @property
    def local(self):
        """Every stage plan depends on at most its own bit."""
        for j, column in enumerate(self.columns):
            seen = {}
            for arm, key in zip(self.versions, column, strict=True):
                if seen.setdefault((arm >> j) & 1, key) != key:
                    return False
        return True

    @property
    def feasible(self):
        return bool(self.rows)


def design(rank: Sequence[int], states: Mapping[int, Sequence[Hashable]], depth: int = 3) -> Design:
    rank = tuple(rank)
    if len(rank) not in (3, 4, 5) or type(depth) is not int or not 1 <= depth <= 3:
        raise ValueError("Need three through five edits and depth one through three")
    versions = (0, *pilot.family(rank))
    if set(states) != set(versions) or max(rank) >= len(states[0]):
        raise ValueError("Wrong stage labels or coverage")
    columns = tuple(zip(*(states[m] for m in versions), strict=True))
    requirements = _requirements(columns, depth)
    n = len(versions) - 1
    cost, *masks = _solve(n, requirements)
    minimum = 3 + cost
    limit = 21 if len(rank) == 3 else 28
    rows = ()
    if minimum <= limit:
        chosen = _pad(masks, n, limit)
        if chosen[0] | chosen[1] | chosen[2] != (1 << n) - 1 or any(
            (m & x).bit_count() < k for x in chosen for m, k in requirements
        ):
            raise ValueError("Coverage lost")
        rows = tuple(
            tuple([0] + [m for j, m in enumerate(versions[1:]) if (x >> j) & 1]) for x in chosen
        )
    return Design(rank, columns, depth, minimum, rows)


def estimate(row, versions, columns, *, keep_rare=False):
    """Predict only identifiable versions, optionally preserving rare measured cells."""
    position = {a: i for i, a in enumerate(versions)}
    columns_out = []
    for j, col in enumerate(columns):
        bins = defaultdict(list)
        for a in row.order:
            bins[col[position[a]]].append(row.elapsed[a][j])
        columns_out.append({key: (sp._median(v), len(v)) for key, v in bins.items()})
    values = {}
    for p, a in enumerate(versions):
        known = []
        for j, col in enumerate(columns):
            key = col[p]
            if key not in columns_out[j]:
                break
            v, count = columns_out[j][key]
            if keep_rare and count < 3 and a in row.elapsed:
                v = row.elapsed[a][j]
            known.append(v)
        if len(known) == len(columns):
            values[a] = tuple(known)
    return values


def forecast(rows: Sequence[pilot.Block], scheme: Design, *, keep_rare=False):
    if (
        not isinstance(scheme, Design)
        or not scheme.feasible
        or len(rows) != 3
        or type(keep_rare) is not bool
    ):
        raise ValueError("Supply a feasible scheme and its pilot")
    versions = scheme.versions
    if (
        any(
            not isinstance(t, pilot.Block)
            or set(t.order) != set(view)
            or len(t.elapsed[0]) != len(scheme.columns)
            for t, view in zip(rows, scheme.rows, strict=True)
        )
        or len({r.token for r in rows}) != 3
    ):
        raise ValueError("Inputs or measured versions disagree")
    if not all(all(t.valid.values()) for t in rows):
        return sp.forecast(rows, scheme.rank, "raw") if len(scheme.rank) == 3 else ()
    seen = frozenset(a for t in rows for a in t.order)
    if seen != frozenset(versions):
        raise ValueError("A version was never checked")
    result = []
    for t in rows:
        v = estimate(t, versions, scheme.columns, keep_rare=keep_rare)
        if set(v) != seen:
            raise ValueError("Unidentified pilot prediction")
        result.append(sp.Forecast(v, seen))
    return tuple(result)


def choose(
    rows: Sequence[pilot.Block],
    target: minimal.Target,
    scheme: Design,
    *,
    job=False,
    keep_rare=False,
) -> sp.Choice | None:
    return sp._nominate(rows, target, scheme.rank, forecast(rows, scheme, keep_rare=keep_rare), job)
