"""Prune matched executions for a fixed conditional repair.

The upper bound allows every missing observation to vote for every
condition. This is safe even if a combination of votes is infeasible.
Reading an action used in a possible return also protects its veto.
The trial neither selects its pilot nor checks real outputs by itself.
"""

from __future__ import annotations

from collections.abc import Mapping

from . import deadlines as dd
from . import pilot, ranges


class Trial:
    """Advance once per request using exactly the versions listed by needed."""

    def __init__(self, plan: dd.Plan, *, anchor_only=False):
        if type(anchor_only) is not bool:
            raise ValueError("Expected a boolean choice of target")
        self.plan = plan
        self.rule = plan.rule
        self.n = plan.design.n
        self.k = plan.design.k
        self.screen = plan.screening
        self.tokens = set()
        self.observed = {a: [] for a in plan.arms[1:]}
        self.covers = tuple(j for j, _ in plan.rule.cases)
        self.limit = 0 if anchor_only else ranges.LAST
        self._needed = plan.arms
        self.cost = plan.screening

    def supported(self, a, level, required):
        """Test all of this action's obligations on observed cells only."""
        if level < 0:
            return True
        data = self.observed[a]
        r = max(0, level - 1)
        if a == self.rule.default:
            return None not in data and sum(v.passed(r) == self.rule.all for v in data) >= required

        if level == 0:
            return sum(v is not None and v.passed(0) != self.rule.all for v in data) >= required
        if a in self.rule.outputs:
            if None in data:
                return False
            for j, b in self.rule.cases:
                if (
                    b == a
                    and sum(v.job >= r and dd.within(j, v.passed(r)) for v in data) < required
                ):
                    return False
        if required <= 0:
            return True
        if required > len(data):
            return False
        masks = (self.rule.all if v is None else v.passed(-r) for v in data)
        return dd.uncovered(masks, self.covers, len(data) - required + 1) is None

    @property
    def needed(self):
        return self._needed

    def update(self):
        # A missing cell may be a hit for one purpose and a miss for another.
        # Optimism on each condition separately can only raise this upper bound.
        for a, values in self.observed.items():
            if self.limit < 0:
                break
            required = self.k - self.n + len(values)
            if self.supported(a, self.limit, required):
                continue
            lo, hi = -1, self.limit
            while hi > lo + 1:
                mid = (lo + hi) // 2
                if self.supported(a, mid, required):
                    lo = mid
                else:
                    hi = mid
            self.limit = lo
        if self.limit < 0 or len(self.tokens) >= self.n:
            self._needed = ()
            return
        required = [0, self.rule.default]
        for a in self.plan.arms[2:]:
            # The action must stay observable in case of a late output mismatch.
            if (self.limit > 0 and a in self.rule.outputs) or not self.supported(
                a, self.limit, self.k
            ):
                required.append(a)
        if not set(required) <= set(self._needed):
            raise RuntimeError("A dropped version would have to return")
        self._needed = tuple(required)

    def add(self, row: pilot.Block):
        if (
            not self.needed
            or row.token in self.plan.tokens
            or row.token in self.tokens
            or set(row.order) != set(self.needed)
            or len(row.elapsed[0]) != self.rule.width
        ):
            raise ValueError("Wrong or repeated input, versions or horizon")
        observations = {a: dd._reading(row, self.plan.limits, a) for a in self.needed[1:]}
        for a, value in observations.items():
            self.observed[a].append(value)
        self.tokens.add(row.token)
        self.cost += len(self.needed)
        self.update()

    def result(self, guards: Mapping[int, bool] | None = None):
        """Return a timing verdict, optionally reduced by separate behavior checks."""
        if self.needed:
            raise ValueError("Some executions are still required")
        level = self.limit
        if level >= 0:
            recommended = {self.rule.default} if level == 0 else self.rule.outputs
            if not all(self.supported(a, level, self.k) for a in self.observed) or any(
                len(self.observed[a]) != self.n for a in recommended
            ):
                raise RuntimeError("Insufficient evidence or untested outputs")
            if guards is not None:
                if any(type(guards.get(a)) is not bool for a in recommended):
                    raise ValueError("Missing behavior check")
                if not guards[self.rule.default]:
                    level = -1
                elif not all(guards[a] for a in recommended):
                    level = 0
        return dd.Report(self.rule, level, self.cost)
