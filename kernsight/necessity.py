"""Conditional release decisions for arbitrary nonempty subsets of a proposed patch.

Edits and protected stages are separate bit masks. A label applies only outside all
earlier labels. For paired outputs the priority assignment agrees with deadlines.plan.
The observed votes can be correlated across edits and choices. The combinatorial
bounds need the same rows for a given edit across all choices.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import NamedTuple

from . import deadlines, grades, minimal, pilot

within = deadlines.within


def per_alternative(n: int, hits: int, misses: int) -> int:
    """Sharp number of distinct one-deadline deletions that one action can witness."""
    if (
        any(type(v) is not int or v <= 0 for v in (n, hits, misses))
        or max(hits, misses) > n
        or hits + misses <= n
    ):
        raise ValueError("Require positive vote cutoffs at most n with hits + misses > n")
    return misses // (hits + misses - n)


def bits(x: int):
    if type(x) is not int or x < 0:
        raise ValueError("Need a nonnegative mask")
    while x:
        bit = x & -x
        yield bit
        x ^= bit


def proper(action: int):
    for other in pilot.subsets(action):
        if other != action:
            yield other


@dataclass(frozen=True)
class Policy:
    """Take the first label covering all requested deadlines, else the full proposal."""

    width: int
    default: int
    labels: tuple[tuple[int, int], ...]

    def __post_init__(self):
        if type(self.width) is not int or self.width < 1:
            raise ValueError("Need a positive stage count")
        if type(self.default) is not int or self.default <= 0 or type(self.labels) is not tuple:
            raise ValueError("A proposal must use edits and a frozen priority order")
        for i, pair in enumerate(self.labels):
            if type(pair) is not tuple or len(pair) != 2:
                raise ValueError("A label is (protected stages, edits)")
            mask, arm = pair
            if (
                type(mask) is not int
                or not 0 <= mask < self.all
                or type(arm) is not int
                or arm <= 0
                or arm == self.default
                or not within(arm, self.default)
                or any(within(mask, m) for m, _ in self.labels[:i])
            ):
                raise ValueError("A non-default label must be reachable and use a proper subset")

    @property
    def all(self):
        return (1 << self.width) - 1

    def choose(self, mask: int) -> int:
        if type(mask) is not int or not 0 <= mask <= self.all:
            raise ValueError("Invalid stage selection")
        return next((arm for m, arm in self.labels if within(mask, m)), self.default)

    def explain(self, mask: int) -> int | None:
        """One inclusion-minimal force for the default. Check the full policy first."""
        if self.choose(mask) != self.default:
            return None
        result = mask
        for i in bits(mask):
            if self.choose(result ^ i) == self.default:
                result ^= i
        return result

    def forces(self) -> tuple[int, ...]:
        """All minimal forces by incremental transversal enumeration. Can be exponential."""
        front = {0}
        for mask, _ in self.labels:
            keep = set()
            for choice in front:
                if not within(choice, mask):
                    keep.add(choice)
                else:
                    keep.update(choice | bit for bit in bits(self.all ^ mask))
            front = set()
            for choice in sorted(keep, key=int.bit_count):
                if not any(within(t, choice) for t in front):
                    front.add(choice)
        return tuple(sorted(front, key=lambda x: (x.bit_count(), x)))


@dataclass(frozen=True)
class Votes:
    """Per-row masks. -1 denotes no eligible choice, even for the job alone.

    On invalid outputs the hard hit mask is -1 and the easy nonmiss mask covers
    every deadline. This distinction prevents invalid subsets from proving necessity.
    """

    width: int
    hard: tuple[int, ...]
    nonmiss: tuple[int, ...]
    valid: bool

    def __post_init__(self):
        if (
            type(self.width) is not int
            or self.width <= 0
            or type(self.valid) is not bool
            or type(self.hard) is not tuple
            or type(self.nonmiss) is not tuple
            or not self.hard
            or len(self.hard) != len(self.nonmiss)
        ):
            raise ValueError("Missing matched outcomes")
        for x, y in zip(self.hard, self.nonmiss, strict=True):
            if (
                type(x) is not int
                or type(y) is not int
                or not -1 <= x <= y < 1 << self.width
                or (x >= 0 and not within(x, y))
            ):
                raise ValueError("A hard hit must preclude an easy miss")

    def hit_rows(self, mask: int):
        return frozenset(i for i, x in enumerate(self.hard) if x >= 0 and within(mask, x))

    def miss_rows(self, mask: int):
        return frozenset(i for i, y in enumerate(self.nonmiss) if y < 0 or not within(mask, y))


def votes(rows: Sequence[pilot.Block], target: minimal.Target, action: int) -> Votes:
    """At the nominal goal the corners coincide on every valid observation."""
    if len({r.token for r in rows}) != len(rows):
        raise ValueError("Repeated request")
    if type(action) is not int or action < 1 or not target.local:
        raise ValueError("Need an intervention and all optional deadlines")
    n = len(target.limits)
    yes, possible = [], []
    ok = True
    for row in rows:
        if not row.valid[action]:
            ok = False
            yes.append(-1)
            possible.append((1 << n) - 1)
            continue
        elapsed = row.elapsed[action]
        mask = -1
        if target.timely(row.elapsed[0], elapsed, total_only=True):
            mask = sum(1 << j for j, t in enumerate(elapsed) if t <= target.limits[j])
        yes.append(mask)
        possible.append(mask)
    return Votes(n, tuple(yes), tuple(possible), ok)


def fit(
    screen: Sequence[pilot.Block],
    target: minimal.Target,
    rank: Sequence[int],
    *,
    width: int | None = None,
) -> Policy | None:
    """Rank by edit count then profile. Pilot outputs and order freeze the labels."""
    if not target.local or target.percent != 20:
        raise ValueError("Use the all-stage pilot with a 20 percent saving")
    chosen = pilot.nominate(
        screen, target, rank, width=len(rank) if width is None else width, rule="separate"
    )
    if not chosen.mask:
        return None
    labels = []
    for size in range(1, chosen.mask.bit_count()):
        current = {}
        for arm in chosen.counts:
            if arm.bit_count() != size or not within(arm, chosen.mask) or arm in chosen.invalid:
                continue
            good = [m for m in votes(screen, target, arm).hard if m >= 0]
            for a, b in combinations(good, 2):
                current.setdefault(a & b, arm)
        for mask, arm in current.items():
            if any(within(mask, d) for d, _ in labels):
                continue
            if not any(mask != d and within(mask, d) for d in current):
                labels.append((mask, arm))
    return Policy(len(target.limits), chosen.mask, tuple(labels))


class Failure(NamedTuple):
    mask: int
    action: int
    obligation: int
    reason: str


def violation(
    policy: Policy,
    table: Mapping[int, Votes],
    hits: int,
    misses: int,
    guards: Mapping[int, bool],
    *,
    anchor_only: bool = False,
) -> Failure | None:
    """One concrete failed obligation or None if every required choice passes."""
    n = len(table[policy.default].hard)
    per_alternative(n, hits, misses)
    for a in pilot.subsets(policy.default):
        if a not in table or len(table[a].hard) != n or table[a].width != policy.width:
            raise ValueError("Need all nonempty subsets and the same requests")
    prior: list[int] = []
    labels = () if anchor_only else policy.labels
    for mask, action in (*labels, (policy.all, policy.default)):
        if guards.get(action) is not True or not table[action].valid:
            return Failure(mask, action, action, "output")
        if len(table[action].hit_rows(mask)) < hits:
            return Failure(mask, action, action, "hits")
        for subset in proper(action):
            other = table[subset]
            if anchor_only:
                if len(other.miss_rows(mask)) < misses:
                    return Failure(mask, action, subset, "misses")
                continue
            masks = (m & mask for m in other.nonmiss if m >= 0)
            bad = deadlines.uncovered(masks, tuple(prior), n - misses + 1)
            if bad is not None:
                return Failure(bad, action, subset, "misses")
        prior.append(mask)
    return None


def pivotal(
    policy: Policy,
    table: Mapping[int, Votes],
    hits: int,
    misses: int,
    force: int,
) -> dict[int, tuple[int, tuple[int, ...]]]:
    """Explain a minimal force by giving the arm and pivotal rows for each removal.

    This reports the measured separation. A caller must have validated the full
    policy and behavior checks before presenting it as a decision.
    """
    if policy.explain(force) != force:
        raise ValueError("Expected an inclusion-minimal set forcing the full proposal")
    result = {}
    used: dict[int, set[int]] = {}
    for bit in bits(force):
        subset = force ^ bit
        arm = policy.choose(subset)
        proof = table[arm]
        n = len(proof.hard)
        per_alternative(n, hits, misses)
        yes = proof.hit_rows(subset)
        no = proof.miss_rows(force)
        shared = yes & no
        prior = used.setdefault(arm, set())
        if (
            len(yes) < hits
            or len(no) < misses
            or len(shared) < hits + len(no) - n
            or prior & shared
        ):
            raise ValueError("Missing pivotal evidence")
        prior.update(shared)
        result[bit] = (arm, tuple(sorted(shared)))
    return result


@dataclass(frozen=True)
class Verdict:
    policy: Policy
    anchor_error: Failure | None
    rule_error: Failure | None
    cost: int

    def recommend(self, mask: int) -> int:
        """A failed complete check can leave the anchor. Zero means abstain."""
        answer = self.policy.choose(mask)
        if self.anchor_error is not None or (
            mask != self.policy.all and self.rule_error is not None
        ):
            return 0
        return answer


@dataclass(frozen=True)
class Plan:
    """Frozen before any confirmation request. The sample size includes no pilot rows."""

    policy: Policy
    target: minimal.Target
    tokens: frozenset[int]
    design: grades.Design
    pilot_cost: int

    @property
    def arms(self):
        return (0, *sorted(pilot.subsets(self.policy.default)))

    @property
    def cost(self):
        return self.pilot_cost + len(self.arms) * self.design.n

    def confirm(self, rows: Sequence[pilot.Block], guards: Mapping[int, bool]) -> Verdict:
        if len(rows) != self.design.n or any(b.token in self.tokens for b in rows):
            raise ValueError("Use the fixed number of new requests")
        data = {arm: votes(rows, self.target, arm) for arm in self.arms[1:]}
        k = self.design.k
        anchor = violation(self.policy, data, k, k, guards, anchor_only=True)
        entire = violation(self.policy, data, k, k, guards)
        return Verdict(self.policy, anchor, entire, self.cost)


def plan(
    screen: Sequence[pilot.Block],
    target: minimal.Target,
    rank: Sequence[int],
    *,
    triple_budget: int = 80,
) -> Plan | None:
    """Use a three-by-eight pilot and add a third size to the competition.

    A larger budget only changes three-edit confirmations. The specified alternative
    is a thirteen-request fixed design at 128 executions. Choose it before confirmation.
    """
    if len(rank) != 3 or type(triple_budget) is not int or triple_budget not in (80, 128):
        raise ValueError("Need three candidates and a preset cap of 80 or 128")
    policy = fit(screen, target, rank)
    if policy is None:
        return None
    count = 1 << policy.default.bit_count()
    cost = 8 * pilot.PILOT
    if count == 8 and triple_budget == 128:
        design = grades.FIXED
    else:
        design = grades.design(cost, count, 26)
    return Plan(policy, target, frozenset(r.token for r in screen), design, cost)
