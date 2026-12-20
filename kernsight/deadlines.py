"""A single, frozen rollback rule indexed by the set of protected stages.

The pilot supplies all labels before confirmation.  A report asserts that
each suggested action is inclusion-minimal, simultaneously for every mask
of stage deadlines.  It says nothing about alternatives outside the proposal.
See docs/deadlines.md for the sampling and behavior assumptions.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations

from . import grades, minimal, pilot, ranges


def within(a: int, b: int) -> bool:
    """True if the set represented by a is a subset of the one represented by b."""
    return a & b == a


def _bitset(x, n):
    return type(x) is int and 0 <= x < 1 << n


@dataclass(frozen=True)
class Rule:
    """A pair (maximal deadline mask, singleton action) per exception to default."""

    width: int
    default: int
    cases: tuple[tuple[int, int], ...] = ()

    def __post_init__(self):
        if (
            type(self.width) is not int
            or self.width < 2
            or not _bitset(self.default, self.width)
            or self.default.bit_count() not in (1, 2)
            or type(self.cases) is not tuple
            or len(self.cases) > 6
        ):
            raise ValueError("Expected one or two changes and at most six exceptions")
        for i, entry in enumerate(self.cases):
            if type(entry) is not tuple or len(entry) != 2:
                raise ValueError("A case must be a pair of masks")
            deadline, edit = entry
            if (
                not _bitset(deadline, self.width)
                or deadline == self.all
                or not _bitset(edit, self.width)
                or edit.bit_count() != 1
                or self.default.bit_count() != 2
                or not within(edit, self.default)
                or any(
                    within(deadline, other) or within(other, deadline)
                    for other, _ in self.cases[:i]
                )
            ):
                raise ValueError("Cases must be incomparable and use a proper singleton")

    @property
    def all(self):
        return (1 << self.width) - 1

    @property
    def outputs(self):
        return frozenset({self.default, *(a for _, a in self.cases)})

    @property
    def single_gate(self):
        """Return a bit mask, zero if more than one deadline can matter."""
        if len(self.cases) != 1:
            return 0
        other = self.all ^ self.cases[0][0]
        return other if other.bit_count() == 1 else 0

    def lookup(self, deadlines: int):
        if not _bitset(deadlines, self.width):
            raise ValueError("Unknown deadline")
        return next((a for d, a in self.cases if within(deadlines, d)), self.default)


@dataclass(frozen=True)
class Plan:
    rule: Rule
    limits: tuple[float, ...]
    tokens: frozenset[int]
    screening: int
    design: grades.Design

    def __post_init__(self):
        if len(self.limits) != self.rule.width or len(self.tokens) != pilot.PILOT:
            raise ValueError("Plan and pilot do not match")
        if self.screening not in (12, 21) or self.cost > 80:
            raise ValueError("Unsupported pilot or cost")

    @property
    def arms(self):
        return (0, *pilot.subsets(self.rule.default))

    @property
    def cost(self):
        return self.screening + self.design.n * len(self.arms)

    def confirm(self, rows: Sequence[pilot.Block], guard: Mapping[int, bool]) -> Report:
        """One decision on a complete fixed schedule, with independent output checks."""
        if len(rows) != self.design.n:
            raise ValueError("Need the exact confirmation horizon")
        scores = Panel(self, rows, guard)
        return Report(self.rule, scores.level(self.design.k), self.cost)


@dataclass(frozen=True)
class Report:
    rule: Rule
    level: int
    cost: int

    def recommend(self, deadlines: int, radius_bp: int = 0) -> int:
        """Return zero for abstention.  A level-zero report covers only the anchor."""
        if type(radius_bp) is not int or radius_bp < 0:
            raise ValueError("Radius must be a nonnegative number of basis points")
        action = self.rule.lookup(deadlines)
        required = 0 if deadlines == self.rule.all and radius_bp == 0 else 1 + radius_bp
        return action if self.level >= required else 0


def plan(rows: Sequence[pilot.Block], target: minimal.Target, rank: Sequence[int]) -> Plan | None:
    """Use the original all-deadline pilot. Only pilot requests enter this function."""
    if (
        not isinstance(target, minimal.Target)
        or not target.local
        or target.percent != 20
        or len(rank) not in (2, 3)
    ):
        raise ValueError("Need all deadlines, a 20% saving and two or three ranked changes")
    candidate = pilot.nominate(rows, target, rank, rule="separate")
    if not candidate.mask:
        return None

    sets: dict[int, int] = {}
    if candidate.mask.bit_count() == 2:
        for bit in rank:
            m = 1 << bit
            if not within(m, candidate.mask) or m in candidate.invalid:
                continue
            passed = []
            for r in rows:
                if target.timely(r.elapsed[0], r.elapsed[m], total_only=True):
                    passed.append(
                        sum(
                            (1 << j)
                            for j, time in enumerate(r.elapsed[m])
                            if time <= target.limits[j]
                        )
                    )
            # A majority of three hits is witnessed by two actual requests.
            for left, right in combinations(passed, 2):
                sets.setdefault(left & right, m)

    labels = [(d, a) for d, a in sets.items() if not any(within(d, k) and d != k for k in sets)]
    priority = {1 << b: i for i, b in enumerate(rank)}
    cases = tuple(sorted(labels, key=lambda p: (priority[p[1]], p[0])))
    rule = Rule(len(target.limits), candidate.mask, cases)
    design = grades.design(
        candidate.executions, 1 << candidate.mask.bit_count(), 26 if len(rank) == 3 else 17
    )
    return Plan(rule, tuple(target.limits), candidate.tokens, candidate.executions, design)


def uncovered(masks: Iterable[int], covers: tuple[int, ...], required: int) -> int | None:
    """Find a deadline mask in >=required observations but in no pilot downset.

    A negative mask represents no sets, even the empty set.  Keep the largest
    multiplicity for each exact intersection.  An intersection already covered
    by some label cannot become uncovered by adding another restriction.
    """
    if type(required) is not int or required < 1:
        raise ValueError("Positive multiplicity required")
    counts = Counter(
        mask for mask in masks if mask >= 0 and not any(within(mask, d) for d in covers)
    )
    if sum(counts.values()) < required:
        return None
    prev: dict[int, int] = {}
    for mask, count in counts.most_common():
        if count >= required:
            return mask
        now = {mask: count}
        for past, n in prev.items():
            common = mask & past
            if any(within(common, d) for d in covers):
                continue
            if n + count >= required:
                return common
            now[common] = max(now.get(common, 0), n + count)
        for common, n in now.items():
            prev[common] = max(prev.get(common, 0), n)
    return None


@dataclass(frozen=True)
class _Reading:
    # Largest signed radius at which the relative and overall thresholds
    # pass. Negative radius relaxes the thresholds. Limits are inclusive.
    job: int
    stages: tuple[int, ...]

    def passed(self, r):
        if self.job < r:
            return -1
        return sum(1 << j for j, last in enumerate(self.stages) if last >= r)


def _reading(row, limits, arm):
    if not row.valid[arm]:
        return None
    current = sum(row.elapsed[0])
    edited = row.elapsed[arm]
    if len(edited) != len(limits):
        raise ValueError("Stage count changed")
    # A strict comparison at exact equality fails, even on the relaxed side.
    relative = ranges.SCALE - ranges.GAIN - 1 - (ranges.SCALE * sum(edited)) // current
    total = ranges._slack(sum(edited), sum(limits))[0]
    stages = tuple(ranges._slack(t, cap)[0] for t, cap in zip(edited, limits, strict=True))
    return _Reading(min(relative, total), stages)


class Panel:
    """A complete array, for confirmation, independent assessment or auditing."""

    def __init__(self, fixed: Plan, rows: Sequence[pilot.Block], guard: Mapping[int, bool]):
        self.n = len(rows)
        tokens = {row.token for row in rows}
        if not self.n or len(tokens) != self.n or fixed.tokens & tokens:
            raise ValueError("Need distinct fresh requests")
        self.rule = fixed.rule
        self.arms = fixed.arms[1:]
        self.observed = {}
        self.good = {}
        for a in self.arms:
            if type(guard.get(a)) is not bool or any(
                a not in row.valid or len(row.elapsed[0]) != fixed.rule.width for row in rows
            ):
                raise ValueError("Incomplete arm, check or measurement")
            self.observed[a] = tuple(_reading(row, fixed.limits, a) for row in rows)
            self.good[a] = guard[a] and all(row.valid[a] for row in rows)

    def hits(self, a, d, radius=0):
        """Number of valid hits with the specified deadlines at the hard corner."""
        return sum(
            t is not None and t.job >= radius and within(d, t.passed(radius))
            for t in self.observed[a]
        )

    def misses(self, a, d, radius=0):
        """Number of valid misses by the smaller arm at the easy corner."""
        return sum(
            t is not None and (t.job < -radius or not within(d, t.passed(-radius)))
            for t in self.observed[a]
        )

    def anchor(self, k):
        a, d = self.rule.default, self.rule.all
        return (
            self.good[a]
            and self.hits(a, d) >= k
            and all(self.misses(b, d) >= k for b in self.arms[1:])
        )

    def complete(self, k, radius=0, *, constant=False):
        """Check all assignments by containment, without iterating over 2**width."""
        if type(k) is not int or k < 1 or type(radius) is not int or not 0 <= radius <= ranges.GAIN:
            raise ValueError("Invalid number of votes or radius")
        rule = self.rule
        cases = () if constant else rule.cases
        if not self.good[rule.default] or self.hits(rule.default, rule.all, radius) < k:
            return False
        if any(not self.good[a] or self.hits(a, d, radius) < k for d, a in cases):
            return False
        covers = tuple(d for d, _ in cases)
        for a in self.arms[1:]:
            # Missing validity counts against a miss, including on the empty mask.
            non_misses = (rule.all if t is None else t.passed(-radius) for t in self.observed[a])
            if uncovered(non_misses, covers, self.n + 1 - k) is not None:
                return False
        return True

    def level(self, k: int, *, constant=False) -> int:
        """Largest certified level. -1 abstains, 0 preserves just the original claim."""
        if type(k) is not int or k < 1:
            raise ValueError("Positive vote threshold required")
        if not self.anchor(k):
            return -1
        if not self.complete(k, constant=constant):
            return 0
        lo, hi = 0, ranges.GAIN + 1
        while lo + 1 < hi:
            r = (lo + hi) // 2
            if self.complete(k, r, constant=constant):
                lo = r
            else:
                hi = r
        return 1 + lo
