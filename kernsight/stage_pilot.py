"""Pick a candidate from repeated stage measurements within a request.

Only the three pilot requests pass through this module. Timing estimates
are private prediction records, never measurement blocks. Confirmation
must use raw clocks on fresh requests. See docs/stage-pilot.md.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import combinations

from . import deadlines, grades, minimal, pilot

MODES = ("raw", "pool", "repeat", "rotate", "once")


def schedule(rank: Sequence[int], *, once: bool = False) -> tuple[tuple[int, ...], ...]:
    """Required version sets in each request. Shuffle before executing."""
    r = tuple(rank)
    if len(r) not in (3, 4, 5) or type(once) is not bool or (once and len(r) != 5):
        raise ValueError("Use three through five edits, or five for the comparison schedule")
    pilot.family(r)
    pairs = tuple(combinations(range(len(r)), 2))
    if once:
        groups = [(range(5), set(pairs) - set(pairs[i::3])) for i in range(3)]
    elif len(r) == 3:
        groups = [(range(3), set())] * 3
    elif len(r) == 4:
        groups = [
            (range(4), {(0, 1), (2, 3)}),
            ((1, 2), {(1, 2)}),
            ((0, 3), {(0, 3)}),
        ]
    else:
        groups = [
            ((0, 1, 2), {(0, 1), (0, 2), (1, 2), (3, 4)}),
            ((3,), {(0, 3), (1, 3), (2, 4)}),
            ((4,), {(0, 4), (1, 4), (2, 3)}),
        ]

    def mask(i):
        return 1 << r[i]

    return tuple(
        (
            0,
            *(mask(i) for i in singles),
            *(mask(i) | mask(j) for i, j in pairs if (i, j) not in absent),
        )
        for singles, absent in groups
    )


def _median(values):
    v = sorted(values)
    n = len(v)
    if n == 0:
        raise ValueError("A stage state was not measured")
    return (v[(n - 1) // 2] + v[n // 2] + 1) // 2


@dataclass(frozen=True)
class Forecast:
    """Nomination inputs only. In particular, not a pilot.Block or a vote."""

    costs: Mapping[int, tuple[int, ...]]
    eligible: frozenset[int]


def _columns(t, arms, owners):
    by_stage = []
    for i, owner in enumerate(owners):
        flag = 0 if owner is None else 1 << owner
        samples = {0: []}
        if flag:
            samples[flag] = []
        for a in t.order:
            samples[a & flag].append(t.elapsed[a][i])
        by_stage.append((flag, {k: _median(v) for k, v in samples.items()}))
    return {a: tuple(vals[a & flag] for flag, vals in by_stage) for a in arms}


def forecast(rows: Sequence[pilot.Block], rank: Sequence[int], mode: str = "pool"):
    """Use exactly the scheduled executions. Restrict dense archives before calling."""
    rank = tuple(rank)
    if (
        mode not in MODES
        or mode in ("raw", "repeat", "rotate")
        and len(rank) != 3
        or len(rows) != 3
        or any(not isinstance(t, pilot.Block) for t in rows)
    ):
        raise ValueError("Invalid pilot or mode")
    required = schedule(rank, once=mode == "once")
    width = len(rows[0].elapsed[0])
    if (
        any(
            set(r.order) != set(expected) or len(r.elapsed[0]) != width
            for r, expected in zip(rows, required, strict=True)
        )
        or max(rank) >= width
        or len({b.token for b in rows}) != 3
    ):
        raise ValueError("Wrong pilot arms, stages or request identities")
    if not all(all(t.valid.values()) for t in rows):
        if len(rank) > 3:
            return ()
        mode = "raw"
    if mode == "raw":
        return tuple(
            Forecast(dict(r.elapsed), frozenset(a for a in r.order if r.valid[a])) for r in rows
        )
    family = (0, *pilot.family(rank))
    observed = frozenset(a for r in rows for a in r.order)
    if set(family) != observed:
        raise ValueError("Missing physical alternatives")
    if mode == "repeat":
        pool = {
            a: tuple(_median(t.elapsed[a][j] for t in rows) for j in range(width)) for a in family
        }
        return tuple(Forecast(dict(pool), observed) for _ in rows)
    mapping = dict(zip(rank, rank[1:] + rank[:1] if mode == "rotate" else rank, strict=True))
    owners = tuple(mapping.get(i) for i in range(width))
    return tuple(Forecast(_columns(t, family, owners), observed) for t in rows)


@dataclass(frozen=True)
class Plan:
    """A frozen prediction with an explicit screening budget and fresh horizon."""

    rule: deadlines.Rule
    limits: tuple[float, ...]
    tokens: frozenset[int]
    screening: int
    design: grades.Design
    job_only: bool = False

    def __post_init__(self):
        if (
            not isinstance(self.rule, deadlines.Rule)
            or not isinstance(self.limits, tuple)
            or self.rule.width != len(self.limits)
            or not all(math.isfinite(v) and v > 0 for v in self.limits)
            or not isinstance(self.tokens, frozenset)
            or any(type(t) is not int for t in self.tokens)
            or len(self.tokens) != 3
            or type(self.screening) is not int
            or self.screening not in (21, 25, 28)
            or not isinstance(self.design, grades.Design)
            or self.design.n != (13 if self.rule.default.bit_count() == 2 else 26)
            or self.design.k < (10 if self.rule.default.bit_count() == 2 else 18)
            or type(self.job_only) is not bool
            or (self.job_only and self.rule.cases)
            or self.cost > 80
        ):
            raise ValueError("Incompatible pilot, cost or target")

    @property
    def arms(self):
        return (0, *pilot.subsets(self.rule.default))

    @property
    def cost(self):
        return self.screening + len(self.arms) * self.design.n

    def _evidence(self, rows: Sequence[pilot.Block], guard: Mapping[int, bool]):
        if len(rows) != self.design.n or not all(
            isinstance(r, pilot.Block) and set(r.order) == set(self.arms) for r in rows
        ):
            raise ValueError("Supply just the measured confirmation arms and horizon")
        return deadlines.Panel(self, rows, guard)

    def confirm(self, rows: Sequence[pilot.Block], guard: Mapping[int, bool]):
        """Full local rule, with unaltered times only."""
        if self.job_only:
            raise ValueError("Job-only nomination does not supply a local rule")
        evidence = self._evidence(rows, guard)
        return deadlines.Report(self.rule, evidence.level(self.design.k), self.cost)

    def confirm_job(self, rows: Sequence[pilot.Block], guard: Mapping[int, bool]) -> int:
        """One prespecified job-only test. Return the arm or zero on abstention."""
        if not self.job_only:
            raise ValueError("Expected a job-only pilot")
        x = self._evidence(rows, guard)
        a = self.rule.default
        k = self.design.k
        if x.good[a] and x.hits(a, 0) >= k and all(x.misses(b, 0) >= k for b in x.arms if b != a):
            return a
        return 0


@dataclass(frozen=True)
class Choice:
    rule: Plan
    switch: Plan
    fixed: Plan


def choose(
    rows: Sequence[pilot.Block],
    target: minimal.Target,
    rank: Sequence[int],
    mode: str = "pool",
    *,
    job=False,
) -> Choice | None:
    """No confirmation or assessment input. For job-only pilots use J=0 only."""
    rank = tuple(rank)
    return _nominate(rows, target, rank, forecast(rows, rank, mode), job)


def _nominate(rows, target, rank, predictions, job):
    """Shared ordering and vetoes for the two validated pilot designs."""
    if (
        not isinstance(target, minimal.Target)
        or target.percent != 20
        or not target.local
        or type(job) is not bool
    ):
        raise ValueError("Expected the stage-aware 20 percent target")
    if not predictions:
        return None
    width = len(target.limits)
    if len(rows[0].elapsed[0]) != width:
        raise ValueError("Different deadline dimension")
    full = (1 << width) - 1
    actions = pilot.family(rank)
    votes = {}
    good = {}
    for a in actions:
        masks = []
        for t in predictions:
            v = t.costs[a]
            if a not in t.eligible:
                masks.append(None)
            elif not target.timely(t.costs[0], v, total_only=True):
                masks.append(-1)
            else:
                masks.append(
                    sum(
                        1 << i
                        for i, (x, y) in enumerate(zip(v, target.limits, strict=True))
                        if x <= y
                    )
                )
        votes[a] = masks
        good[a] = None not in masks

    def hits(a, j):
        return sum(x is not None and x >= 0 and deadlines.within(j, x) for x in votes[a])

    def fits(a, j):
        if not good[a] or hits(a, j) < 2:
            return False
        for b in pilot.subsets(a):
            if b != a and sum(x is not None for x in votes[b]) - hits(b, j) < 2:
                return False
        return True

    anchor = next((a for a in actions if fits(a, 0 if job else full)), 0)
    if not anchor:
        return None
    screen = sum(len(t.order) for t in rows)
    horizon = grades.FIXED if anchor.bit_count() == 2 else grades.best(26)
    fixed = Plan(
        deadlines.Rule(width, anchor),
        tuple(target.limits),
        frozenset(r.token for r in rows),
        screen,
        horizon,
        job,
    )
    if job or anchor.bit_count() == 1:
        return Choice(fixed, fixed, fixed)
    singles = [1 << v for v in rank if anchor & (1 << v)]
    exceptions = {}
    for a in singles:
        if good[a]:
            eligible = [v for v in votes[a] if v is not None and v >= 0]
            for x, y in combinations(eligible, 2):
                exceptions.setdefault(x & y, a)
    cases = [
        (j, a)
        for j, a in exceptions.items()
        if not any(k != j and deadlines.within(j, k) for k in exceptions)
    ]
    cases.sort(key=lambda x: (singles.index(x[1]), x[0]))
    rule = replace(fixed, rule=deadlines.Rule(width, anchor, tuple(cases)))
    simple = next((a for a in singles if fits(a, 0)), None)
    switch = fixed
    if simple is not None:
        gate = max(range(width), key=lambda i: hits(simple, full ^ (1 << i)))
        switch = replace(fixed, rule=deadlines.Rule(width, anchor, ((full ^ (1 << gate), simple),)))
    return Choice(rule, switch, fixed)
