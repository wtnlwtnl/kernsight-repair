"""Report the strongest of three nested claims on one pilot-selected action.

No treatment is reselected after testing starts. For the hypotheses and
per-trigger sampling assumptions see docs/grades.md.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import IntEnum
from fractions import Fraction
from functools import lru_cache

from . import pilot as p


class Level(IntEnum):
    NONE = 0
    RESTORE = 1
    MINIMAL = 2
    MATCHED = 3


@dataclass(frozen=True)
class Design:
    n: int
    k: int

    def __post_init__(self):
        if (
            type(self.n) is not int
            or type(self.k) is not int
            or not 0 < self.k <= self.n
            or self.tail(Fraction(1, 2)) > Fraction(1, 20)
        ):
            raise ValueError("Need a valid fixed horizon with size at most 0.05")

    def tail(self, q: Fraction):
        if not 0 <= q <= 1:
            raise ValueError("Invalid support probability")
        return sum(
            math.comb(self.n, x) * q**x * (1 - q) ** (self.n - x) for x in range(self.k, self.n + 1)
        )


FIXED = Design(13, 10)
PURPOSE = {"levels": "separate", "pass": "pass", "joint": "joint"}


@lru_cache(maxsize=128)
def best(limit: int):
    """Exact binomial power at 0.8, subject to size 0.05. Prefer fewer draws on ties."""
    if type(limit) is not int or limit < 5:
        raise ValueError("Insufficient budget for the stated error bound")
    options = []
    for n in range(5, limit + 1):
        numer = 0
        for j in range(n, -1, -1):
            numer += math.comb(n, j)
            if 20 * numer > 2**n:
                options.append(Design(n, j + 1))
                break
    return max(options, key=lambda plan: (plan.tail(Fraction(4, 5)), -plan.n))


def design(pilot_cost, arm_count, available, *, budget=80, fixed=False):
    if (
        any(type(x) is not int for x in (pilot_cost, arm_count, available, budget))
        or arm_count < 2
        or pilot_cost < 0
        or available < 1
        or budget < 0
    ):
        raise ValueError("Invalid measurement budget")
    capacity = min((budget - pilot_cost) // arm_count, available)
    if fixed:
        if capacity < FIXED.n:
            raise ValueError("The fixed comparison does not fit")
        return FIXED
    return best(capacity)


def level(count, components, joint, threshold):
    """Strongest statement, including the single-action special case."""
    if count < threshold:
        return Level.NONE
    if not components:
        return Level.MATCHED
    if joint >= threshold:
        return Level.MATCHED
    if min(components) >= threshold:
        return Level.MINIMAL
    return Level.RESTORE


@dataclass(frozen=True)
class Decision:
    mask: int
    claim: Level
    blocks: int
    subset_blocks: int
    executions: int
    full_cost: int
    horizon: int
    threshold: int
    invalid: bool

    @property
    def eligible(self):
        """A pass-only comparator may separately use level 1."""
        return self.mask if self.claim >= Level.MINIMAL else 0


def decision(mode, hits, misses, joint, k):
    if mode == "pass":
        return Level.RESTORE if hits >= k else Level.NONE
    if mode == "joint":
        return Level.MATCHED if joint >= k else Level.NONE
    if mode != "levels":
        raise ValueError("Unknown rule")
    return level(hits, misses, joint, k)


class Trial:
    """One-pass controller. The current request list is frozen before an observation."""

    def __init__(self, choice: p.Nominee, available: int, *, mode="levels", budget=80, fixed=False):
        if not choice.mask or choice.rule != PURPOSE.get(mode):
            raise ValueError("Select exactly one action using the intended rule first")
        self.choice = choice
        self.mode = mode
        self.all = p.contrasts(choice.mask, choice.rule)
        self.design = design(
            choice.executions, len(self.all), available, budget=budget, fixed=fixed
        )
        self.seen = set()
        self.hits = 0
        self.joint = 0
        self.misses = [0] * (len(self.all) - 2)
        self.subset_blocks = 0
        self.invalid = False
        self.executions = choice.executions

    @property
    def needed(self):
        n, k = self.design.n, self.design.k
        remaining = n - len(self.seen)
        if (
            self.invalid
            or not remaining
            or self.hits + remaining < k
            or (self.mode == "joint" and self.joint + remaining < k)
        ):
            return ()
        if not self.misses:
            return self.all
        joint_resolved = self.joint >= k or self.joint + remaining < k
        settled = min(self.misses) >= k or min(self.misses) + remaining < k
        if joint_resolved and (self.mode == "joint" or settled):
            return self.all[:2]
        return self.all

    def add(self, row):
        arms = self.needed
        if not arms:
            raise ValueError("Already finished")
        if row.token in self.choice.tokens or row.token in self.seen:
            raise ValueError("A block must not be reused")
        b = row.restrict(arms)
        mask = self.choice.mask
        all_subsets = len(arms) > 2
        events = b.witness(mask, self.choice.target, "separate" if all_subsets else "pass")
        if len(events) != len(arms) - 1:
            raise ValueError("Expected one observation per tested condition")
        self.seen.add(b.token)
        self.executions += len(arms)
        self.invalid |= not b.valid[mask]
        self.hits += int(events[0])
        if all_subsets:
            self.subset_blocks += 1
            for j, v in enumerate(events[1:]):
                self.misses[j] += int(v)
        if all_subsets or not self.misses:
            self.joint += int(all(events))

    def result(self):
        if self.needed:
            raise ValueError("Incomplete confirmation")
        n, k = self.design.n, self.design.k
        claim = Level.NONE
        if not self.invalid and len(self.seen) == n:
            claim = decision(self.mode, self.hits, self.misses, self.joint, k)
        return Decision(
            self.choice.mask,
            claim,
            len(self.seen),
            self.subset_blocks,
            self.executions,
            self.choice.executions + n * len(self.all),
            n,
            k,
            self.invalid,
        )


def decide(choice, stream, available, *, mode="levels", budget=80, fixed=False):
    if choice.rule != PURPOSE.get(mode) or choice.executions > budget:
        raise ValueError("Invalid pilot or budget")
    if not choice.mask:
        return Decision(0, Level.NONE, 0, 0, choice.executions, choice.executions, 0, 0, False)
    trial = Trial(choice, available, mode=mode, budget=budget, fixed=fixed)
    for row in stream:
        trial.add(row)
        if not trial.needed:
            return trial.result()
    raise ValueError("Missing confirmation draws")
