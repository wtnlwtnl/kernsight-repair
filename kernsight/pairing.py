"""Audit frozen timing reports when the pairing of fresh measurements is lost.

Keep each vector of stage times intact. Within a batch the unknown is
a bijection from each alternative's rows to installed rows. No searching
for favorable matches, new choices or admissible intervals in the pilot.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from math import isfinite

from . import deadlines as dd
from . import pilot, ranges


@dataclass(frozen=True)
class Interval:
    """The assignments map original alternative row number to control row number."""

    low: int
    high: int
    valid: int
    low_order: tuple[int, ...]
    high_order: tuple[int, ...]

    @property
    def least_misses(self):
        return self.valid - self.high

    @property
    def most_misses(self):
        return self.valid - self.low


def partition(n: int, groups: Sequence[str] | None):
    if groups is None:
        return (tuple(range(n)),)
    if (
        isinstance(groups, str)
        or len(groups) != n
        or not all(isinstance(x, str) and x.strip() for x in groups)
    ):
        raise ValueError("Use one nonempty stratum identifier per row")
    index = {}
    for i, g in enumerate(groups):
        index.setdefault(g, []).append(i)
    return tuple(tuple(q) for q in index.values())


def _extremes(controls, requirements, strata):
    n = len(controls)
    low = high = 0
    first = [-1] * n
    second = [-1] * n
    for positions in strata:
        right = sorted(positions, key=controls.__getitem__)
        left = sorted(positions, key=requirements.__getitem__)
        width = len(positions)
        lo = 0
        hi = width
        b = 0
        for j, c in enumerate(right):
            while b < width and requirements[left[b]] < controls[c]:
                b += 1
            # b thresholds have to fit into the j preceding control slots
            # to avoid any hits. At most width-1-j controls remain after c.
            lo = max(lo, b - j)
            hi = min(hi, b + width - 1 - j)
        for i, a in enumerate(left):
            first[a] = right[(i - lo) % width]
            second[a] = right[(i - hi) % width]
        low += lo
        high += hi
    return low, high, tuple(first), tuple(second)


def bounds(
    control: Sequence[int],
    alternative: Sequence[int],
    eligible: Sequence[bool],
    valid: Sequence[bool],
    *,
    saving_bp: int = 2000,
    groups: Sequence[str] | None = None,
) -> Interval:
    """Exact hit extremes on fixed rows and strict savings in basis points.

    'eligible' covers total and stage ceilings only. Invalid alternative
    observations provide neither a hit nor a miss. All controls must be valid.
    Optional groups prohibit matching rows from different strata.
    """
    n = len(control)
    if (
        n == 0
        or any(len(s) != n for s in (alternative, eligible, valid))
        or type(saving_bp) is not int
        or not 0 <= saving_bp < ranges.SCALE
        or any(type(x) is not int or x <= 0 for values in (control, alternative) for x in values)
        or any(type(x) is not bool for values in (eligible, valid) for x in values)
    ):
        raise ValueError("Inconsistent positive durations, eligibility or savings")
    ceilings = [(ranges.SCALE - saving_bp) * v for v in control]
    impossible = max(ceilings)
    targets = [
        ranges.SCALE * x if e and v else impossible
        for x, e, v in zip(alternative, eligible, valid, strict=True)
    ]
    lo, hi, left, right = _extremes(ceilings, targets, partition(n, groups))
    return Interval(lo, hi, sum(valid), left, right)


def forces(rule: dd.Rule) -> Iterator[int]:
    """Enumerate the minimal sets outside the pilot labels, without scanning all masks."""
    edges = tuple(rule.all ^ m for m, _ in rule.cases)
    if not edges:
        yield 0
        return

    def visit(selected, available):
        # Every selected stage needs its own edge. Adding stages cannot
        # restore that property if it has already been lost.
        private = 0
        remaining = []
        for edge in edges:
            hit = edge & selected
            if not hit:
                remaining.append(edge & available)
            elif hit.bit_count() == 1:
                private |= hit
        if private != selected:
            return
        if not remaining:
            yield selected
            return
        next_edge = min(remaining, key=int.bit_count)
        while next_edge:
            bit = next_edge & -next_edge
            next_edge ^= bit
            # Split by the first member of next_edge that is used.
            available ^= bit
            yield from visit(selected | bit, available)

    yield from visit(0, rule.all)


@dataclass(frozen=True)
class Check:
    arm: int
    deadlines: int
    needs_hit: bool
    radius: int
    count: Interval
    allowed: bool

    @property
    def votes(self):
        return self.count.low if self.needs_hit else self.count.least_misses

    def passed(self, k):
        return self.allowed and self.votes >= k

    @property
    def witness(self):
        return self.count.low_order if self.needs_hit else self.count.high_order


class Panel:
    """Exact all-pairings levels for a fully observed, fixed proposal."""

    def __init__(
        self,
        plan: dd.Plan,
        rows: Sequence[pilot.Block],
        guard: Mapping[int, bool],
        *,
        groups: Sequence[str] | None = None,
    ):
        if any(not isfinite(c) or c <= 0 for c in plan.limits):
            raise ValueError("Expected finite positive ceilings")
        # The same completeness, ticket disjointness and output vetoes
        # are required for matched and unmatched assessments.
        known = dd.Panel(plan, rows, guard)
        self.rule = plan.rule
        self.arms = known.arms
        self.good = known.good
        self.n = known.n
        self.strata = partition(self.n, groups)
        self.control = tuple(sum(row.elapsed[0]) for row in rows)
        self.alternatives = {}
        self.valid = {}
        total = sum(plan.limits)
        for arm in self.arms:
            measured = []
            for row in rows:
                if not row.valid[arm]:
                    measured.append(None)
                    continue
                v = row.elapsed[arm]
                measured.append(
                    (
                        sum(v) * ranges.SCALE,
                        ranges._slack(sum(v), total)[0],
                        tuple(ranges._slack(t, c)[0] for t, c in zip(v, plan.limits, strict=True)),
                    )
                )
            self.alternatives[arm] = tuple(measured)
            self.valid[arm] = sum(item is not None for item in measured)

    def interval(self, arm, mask, *, signed=0):
        """Use positive radii for hit conditions and negative ones for misses."""
        if (
            type(mask) is not int
            or not 0 <= mask <= self.rule.all
            or type(arm) is not int
            or arm not in self.arms
            or type(signed) is not int
            or abs(signed) > ranges.GAIN
        ):
            raise ValueError("Invalid mask, edit or numerical change")
        controls = [(ranges.SCALE - ranges.GAIN - signed) * t for t in self.control]
        cap = max(controls)
        active = tuple(i for i in range(self.rule.width) if mask >> i & 1)
        thresholds = [
            entry[0]
            if entry is not None
            and entry[1] >= signed
            and all(entry[2][j] >= signed for j in active)
            else cap
            for entry in self.alternatives[arm]
        ]
        lo, hi, low_order, high_order = _extremes(controls, thresholds, self.strata)
        return Interval(lo, hi, self.valid[arm], low_order, high_order)

    def checks(self, level, *, constant=False):
        """Boundary obligations suffice for every pairing separately."""
        if type(level) is not int or not 0 <= level <= ranges.LAST:
            raise ValueError("Expected a nonnegative claim level through 2001")
        r = max(level - 1, 0)
        default = self.rule.default
        d = self.rule.all
        yield Check(default, d, True, r, self.interval(default, d, signed=r), self.good[default])
        if level and not constant:
            for mask, a in self.rule.cases:
                yield Check(a, mask, True, r, self.interval(a, mask, signed=r), self.good[a])
        if default.bit_count() == 2:
            masks = (d,) if level == 0 else (0,) if constant else forces(self.rule)
            for mask in masks:
                for a in self.arms[1:]:
                    yield Check(a, mask, False, r, self.interval(a, mask, signed=-r), True)

    def failure(self, level, k, *, constant=False):
        """First failed condition and a matching attaining its worst count."""
        if type(k) is not int or k < 1:
            raise ValueError("Expected a positive vote count")
        return next((v for v in self.checks(level, constant=constant) if not v.passed(k)), None)

    def level(self, k, *, constant=False):
        if self.failure(0, k):
            return -1
        if self.failure(1, k, constant=constant):
            return 0
        low = 1
        high = ranges.LAST + 1
        while low + 1 < high:
            mid = (low + high) // 2
            if self.failure(mid, k, constant=constant):
                high = mid
            else:
                low = mid
        return low


def receipt(data, protected, *, radius_bp=0, groups=None, explain=False):
    """Recompute a dense named receipt, then forget the confirmation matching.

    Input tokens in a returned counterexample are *row positions* after
    the pilot, indexed from zero. This is a sensitivity analysis. It
    does not authenticate the supplied inputs, checks or groups.
    """
    from . import contracts, experiment, minimal

    if isinstance(protected, str):
        raise TypeError("Use a list of protected stage names")
    selected = list(protected)
    observed = experiment.recommend(data, selected, radius_bp=radius_bp)
    if data["schema"] == experiment.SERIAL_VERSION:
        raise ValueError("Serial reversal claims require their assigned orders and pairings")
    if data["schema"] == experiment.ORDERED_VERSION:
        raise ValueError("Reassignment is not defined for ordered receipts")
    if data["prune"] or "pilot" not in data:
        raise ValueError("Need a dense, unpruned receipt with a pilot proposal")
    layout = experiment.Layout(
        tuple(data["stages"]), tuple((name, tuple(stages)) for name, stages in data["sites"])
    )
    bits = {name: 1 << i for i, (name, _) in enumerate(layout.sites)}

    def mask(edits):
        return sum(bits[name] for name in edits)

    blocks = []
    for ticket, records in data["requests"]:
        times = {mask(edit): tuple(ns) for edit, ns, _ in records}
        valid = {mask(edit): check for edit, _, check in records}
        blocks.append(pilot.Block(ticket, tuple(times), times, valid))
    probe, fresh = blocks[: pilot.PILOT], blocks[pilot.PILOT :]
    rank = tuple(data["alarm"]["order"])
    target = minimal.Target(tuple(data["alarm"]["limits_ns"]), rank[:2])
    plan = experiment._design(
        dd.plan(probe, target, rank), data.get("detector", "two"), data["alarm"]
    )
    if not plan or len(fresh) != plan.design.n:
        raise ValueError("Incomplete fresh panel")
    # Absent checks cannot promote any arm. A failed timing claim already
    # blocks the original report regardless of the missing checks.
    guard = dict.fromkeys(plan.arms, False)
    guard.update({mask(edit): all(tests.values()) for edit, tests in data["checks"]})
    k = plan.design.k
    original = plan.confirm(fresh, guard)
    panel = Panel(plan, fresh, guard, groups=groups)
    level = panel.level(k)
    report = dd.Report(plan.rule, level, plan.cost)
    goals = sum(1 << i for i, s in enumerate(layout.stages) if s in selected)
    suggested = layout.names(report.recommend(goals, radius_bp))
    if (
        original.level != data["level"]
        or level > original.level
        or suggested
        and suggested != list(observed or ())
    ):
        raise ValueError("Inconsistent paired and all-pairing replay")
    loss = None
    if level < original.level:
        failure = panel.failure(level + 1, k)
        if not failure or not failure.allowed:
            raise ValueError("Missing timing witness")
        loss = {
            "first_lost_level": level + 1,
            "protected": layout.deadlines(failure.deadlines),
            "edits": layout.names(failure.arm),
            "needs": "hit" if failure.needs_hit else "valid_miss",
            "worst_votes": failure.votes,
            "required": k,
            "confirmation_row_to_control_zero_based": list(failure.witness),
        }
    result = {
        "status": "complete" if level > 0 else "anchor_only" if level == 0 else "abstain",
        "decision_executions": data["observed"],
        "scope": contracts.box(level),
        "protected": selected,
        "radius_bp": radius_bp,
        "suggested_edits": suggested,
        "replayed": True,
        "executed": False,
        "pairing": {
            "mode": "every_within_stratum",
            "strata": len(panel.strata),
            "observed_level": original.level,
            "guaranteed_level": level,
            "observed_edits": list(observed or ()),
            "counterexample": loss,
        },
    }
    if explain:
        from .explain import explain as describe

        result["explanation"] = describe(
            report, goals, stages=layout.stages, edits=tuple(bits), radius_bp=radius_bp
        )
    return result
