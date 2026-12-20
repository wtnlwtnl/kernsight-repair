"""Separate first-alert and recovery scales for frozen, matched experiments."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import component_rules as edits
from . import grades, monitor, pilot
from . import necessity as ns


@dataclass(frozen=True)
class Scale:
    """A relative slowdown of 1/factor requires a saving of 1/(factor+1)."""

    factor: int
    saving_factor: int | None = None

    def __post_init__(self):
        if type(self.factor) is not int or self.factor not in (4, 20):
            raise ValueError("This sensitivity study uses only 25% and 5% slowdowns")

        if self.saving_factor is not None and (
            type(self.saving_factor) is not int or self.saving_factor not in (4, 20)
        ):
            raise ValueError("The saving must correspond to a recorded scale")

    @property
    def ceiling(self):
        return (self.factor + 2) / self.factor

    def first(self, st: monitor.Stream) -> int | None:
        """Earliest arrival completing two readings on the same channel."""
        total = st.times.sum(axis=1) / st.expected.sum(axis=1)
        ratios = np.column_stack((total, st.times / st.expected))
        ref = ratios[: monitor.WARM]
        if len(ratios) <= monitor.WARM or not np.isfinite(ratios).all() or ratios.min() <= 0:
            raise ValueError("Incomplete or invalid stream")
        floor = np.full(ratios.shape[1], self.ceiling)
        floor[0] = 1 + 1 / self.factor
        mad = np.median(np.abs(ref - np.median(ref, axis=0)), axis=0)
        limits = np.maximum(floor, 1 + 4 * 1.4826 * mad)
        high = ratios[monitor.WARM :] / limits > 1
        at = np.flatnonzero((high[1:] & high[:-1]).any(axis=1))
        return int(at[0] + monitor.WARM + 1) if len(at) else None

    def votes(self, rows, limits, arm):
        if type(arm) is not int or arm < 1:
            raise ValueError("Missing action")
        edits.validate(rows, limits, [arm])
        hit_masks = []
        nonmiss = []
        valid = True
        for r in rows:
            values = r.variants[arm]
            if values is None:
                # Invalidities can certify neither a hit nor a miss for any mask.
                valid = False
                hit_masks.append(-1)
                nonmiss.append((1 << len(limits)) - 1)
                continue
            spent = sum(values)
            f = self.saving_factor if self.saving_factor is not None else self.factor
            ok = (f + 1) * spent < f * sum(r.variants[0]) and spent <= sum(limits)
            mask = sum(1 << j for j, v in enumerate(values) if v <= limits[j]) if ok else -1
            hit_masks.append(mask)
            nonmiss.append(mask)
        return ns.Votes(len(limits), tuple(hit_masks), tuple(nonmiss), valid)

    def propose(self, rows, baseline, rank, *, width):
        """Select once, before any confirmation or assessment rows are supplied."""
        if (
            len(rows) != 3
            or not 1 <= len(rank) <= 3
            or sorted(rank) != list(range(len(rank)))
            or (len(rank), width) not in ((3, 2), (3, 3), (2, 2), (1, 1))
        ):
            raise ValueError("Use the recorded pilot and edit family")
        order = pilot.family(rank, width)
        limits = tuple(float(x) * self.ceiling for x in baseline)
        ids = edits.validate(rows, limits, order)
        table = {a: self.votes(rows, limits, a) for a in order}
        policy = edits.select(table, order)
        if policy is None:
            return None
        if width == 2 and len(rank) == 3:
            # Original routine selector orders retained labels by rank then bit mask.
            labels = tuple(sorted(policy.labels, key=lambda x: (order.index(x[1]), x[0])))
            policy = ns.Policy(policy.width, policy.default, labels)
        cost = 3 * (1 + len(order))
        horizon = (
            grades.Design(16, 12)
            if len(rank) == 2
            else grades.design(cost, 1 << policy.default.bit_count(), 26)
        )
        return Proposal(policy, limits, ids, cost, horizon, self)


@dataclass(frozen=True)
class Proposal:
    """An immutable recovery scale travels with every nomination."""

    policy: ns.Policy
    limits: tuple[float, ...]
    tokens: frozenset[int]
    pilot_cost: int
    horizon: grades.Design
    scale: Scale

    @property
    def cost(self):
        return self.pilot_cost + (1 << self.policy.default.bit_count()) * self.horizon.n

    def _judge(self, rows, guard, k):
        arms = tuple(pilot.subsets(self.policy.default))
        if self.tokens & edits.validate(rows, self.limits, arms):
            raise ValueError("Pilot observation reused")
        table = {a: self.scale.votes(rows, self.limits, a) for a in arms}
        original = ns.Policy(self.policy.width, self.policy.default, ())
        decisions = {}
        for key, f in (("rule", self.policy), ("fixed", original)):
            answer = ns.violation(f, table, k, k, guard) is None
            if f.width <= 3:
                # A second check over every protected subset for these small cases.
                direct = []
                for mask in range(1 << f.width):
                    a = f.choose(mask)
                    direct.append(
                        table[a].valid
                        and guard.get(a) is True
                        and min(edits.obligations(table, a, mask)) >= k
                    )
                if answer != all(direct):
                    raise ValueError("Compressed rule disagrees with enumeration")
            decisions[key] = answer
        decisions["anchor"] = (
            ns.violation(self.policy, table, k, k, guard, anchor_only=True) is None
        )
        return decisions

    def confirm(self, rows, guard):
        if len(rows) != self.horizon.n:
            raise ValueError("Need the preset horizon")
        return self._judge(rows, guard, self.horizon.k)

    def assess(self, rows, guard, *, used):
        if not rows or any(r.request in used for r in rows):
            raise ValueError("Missing or reused assessment observations")
        return self._judge(rows, guard, len(rows) // 2 + 1)
