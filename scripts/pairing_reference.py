"""Assignment oracle for the fixed-array study. Independent of sorted thresholds."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy.optimize import linear_sum_assignment

from kernsight import pairing


def fits(value, cap, signed):
    top, base = cap.as_integer_ratio()
    return value * base * 15000 <= top * (15000 - signed)


def hit_table(rows, limits, edit, mask, signed):
    """Use Python integer products even for very long suites, in both directions."""
    active = [idx for idx in range(len(limits)) if (1 << idx) & mask]
    controls = [sum(row.elapsed[0]) * (8000 - signed) for row in rows]
    result = []
    for row in rows:
        times = row.elapsed[edit]
        keep = (
            row.valid[edit]
            and fits(sum(times), sum(limits), signed)
            and all(fits(times[j], limits[j], signed) for j in active)
        )
        needed = sum(times) * 10000
        result.append([keep and needed < c for c in controls])
    return np.array(result, dtype=np.int8)


def verify_assignment(result, matrix, valid, groups):
    """Minimize and maximize a dense binary assignment independently in each stratum."""
    by_stratum = {}
    for i, name in enumerate(groups):
        by_stratum.setdefault(name, []).append(i)
    totals = []
    for high, order in ((False, result.low_order), (True, result.high_order)):
        if sorted(order) != list(range(len(groups))) or any(
            groups[i] != groups[j] for i, j in enumerate(order)
        ):
            raise ValueError("Returned mapping violates one-to-one matching or strata")
        total = 0
        for indices in by_stratum.values():
            costs = matrix[np.ix_(indices, indices)]
            assignment = linear_sum_assignment(costs, maximize=high)
            total += int(costs[assignment].sum())
        if total != int(matrix[np.arange(len(order)), order].sum()):
            raise ValueError("Incorrect extremal witness")
        totals.append(total)
    if (result.low, result.high, result.valid) != (*totals, valid):
        raise ValueError("Incorrect assignment range")


class Checked(pairing.Panel):
    """Every distinct condition passed to this panel is solver-checked."""

    def __init__(self, plan, rows, guard, *, groups=None):
        super().__init__(plan, rows, guard, groups=groups)
        self.rows = rows
        self.limits = plan.limits
        self.groups = ("pool",) * self.n if groups is None else groups
        self.interval = lru_cache(maxsize=None)(self.interval)

    def interval(self, arm, mask, *, signed=0):
        result = super().interval(arm, mask, signed=signed)
        matrix = hit_table(self.rows, self.limits, arm, mask, signed)
        verify_assignment(result, matrix, sum(r.valid[arm] for r in self.rows), self.groups)
        return result

    @property
    def conditions(self):
        return self.interval.cache_info().misses
