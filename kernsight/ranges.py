"""Confirm the targets for which one fixed action has positive evidence of minimality.

Level 0 denotes a point. Levels 1+r include optional constraints and
r basis points of variation. The default path is fixed before fresh
requests. See docs/ranges.md for its sampling assumptions.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import comb, isfinite

from . import grades, minimal, pilot, resources

SCALE = 10_000
GAIN = 2000
CAP = 15_000
LAST = GAIN + 1
REPORT = (0, 1, 101, 501, 1001, LAST)


def _slack(value, limit):
    """Integer steps by which a 1.5x ceiling can tighten or be missed on relaxation."""
    a, b = limit.as_integer_ratio()
    # An equality is a ceiling hit. A valid miss therefore needs strict excess.
    left = CAP * (a - value * b)
    return left // a, (-left - 1) // a


@dataclass(frozen=True)
class Geometry:
    """Timing and optional byte ceilings. Anchor comparisons use every requested cap."""

    total: float
    limits: tuple[float, ...] = ()
    local: bool = False
    byte_limit: int | None = None

    def __post_init__(self):
        if (
            not all(isfinite(x) and x > 0 for x in (self.total, *self.limits))
            or type(self.local) is not bool
            or (self.local and not self.limits)
            or (self.limits and self.byte_limit is not None)
            or (
                self.byte_limit is not None
                and (type(self.byte_limit) is not int or self.byte_limit <= 0)
            )
        ):
            raise ValueError("Expected time limits or a joint time and size requirement")

    @classmethod
    def from_target(cls, target):
        if isinstance(target, minimal.Target) and target.percent == 20:
            return cls(sum(target.limits), tuple(target.limits), target.local)
        if isinstance(target, resources.EncodingTarget) and target.overhead is not None:
            return cls(target.limit, byte_limit=SCALE + 100 * target.overhead)
        raise ValueError("Expected an anchor at 20% with known contract axes")

    def score(self, control, result):
        """Return the last true level for a hit and a miss, and first failure at a free gain."""
        if len(control) != len(result):
            raise ValueError("Different workload shapes")
        if self.byte_limit is None:
            if len(result) != (len(self.limits) or 1):
                raise ValueError("Wrong number of stages")
            now, after = sum(control), sum(result)
            local = min((_slack(t, cap)[0] for t, cap in zip(result, self.limits)), default=GAIN)
            aux_ok = not self.local or local >= 0
        else:
            if len(result) != 2:
                raise ValueError("Expected (time, bytes)")
            now, size = control
            after, compressed = result
            local = (self.byte_limit * size - SCALE * compressed) // size
            aux_ok = local >= 0
        absolute, missed = _slack(after, self.total)
        # g is the first integer gain at which strict relative improvement fails.
        g = SCALE - (SCALE * after) // now
        gain_ok = g - GAIN - 1
        anchor = g if aux_ok and absolute >= 0 else 0
        hit = anchor > GAIN
        tight = min(GAIN, absolute, local, gain_ok)
        loose = min(GAIN, max(missed, GAIN - g))
        return (
            1 + tight if tight >= 0 else 0 if hit else -1,
            1 + loose if loose >= 0 else -1 if hit else 0,
            max(0, anchor),
        )

    def votes(self, row: pilot.Block, mask, keys=None):
        """Arm levels and free-gain breakpoints. Invalid results never support a vote."""
        ids = tuple(pilot.subsets(mask)) if keys is None else tuple(keys)
        if (
            not ids
            or ids[0] != mask
            or len(set(ids)) != len(ids)
            or any(not m or m & mask != m for m in ids)
        ):
            raise ValueError("Expected a nominee and its designated subsets")
        levels = []
        margins = []
        for i, m in enumerate(ids):
            if not row.valid[m]:
                levels.append(-1)
                margins.append(0 if not i else SCALE)
                continue
            h, f, b = self.score(row.elapsed[0], row.elapsed[m])
            levels.append(h if not i else f)
            margins.append(b)
        return tuple(levels), tuple(margins)


@lru_cache(maxsize=256)
def threshold(n, multiplicity=1):
    """Smallest admissible fixed threshold, returning n+1 if there is none."""
    if (
        type(n) is not int
        or not 0 < n <= 10000
        or type(multiplicity) is not int
        or multiplicity < 1
    ):
        raise ValueError("Positive number of trials and comparisons required")
    numer = 0
    for k in range(n, -1, -1):
        numer += comb(n, k)
        if numer * multiplicity * 20 > 2**n:
            return k + 1
    raise AssertionError


def kth(seq, k):
    return sorted(seq, reverse=True)[k - 1]


def level(votes, k, matched=False):
    """Dense reference. An impossible threshold yields an empty statement."""
    if not votes or not isinstance(k, int) or k < 1 or not votes[0]:
        raise ValueError("Missing votes")
    if k > len(votes):
        return -1
    if matched:
        return kth([min(v) for v in votes], k)
    return min(kth(col, k) for col in zip(*votes, strict=True))


def free(margins, k):
    """Inclusive interval on the integer basis-point grid. None denotes an empty range."""
    if not margins or k < 1 or not margins[0]:
        raise ValueError("Expected nonempty matched margin observations")
    if k > len(margins):
        return None
    passes, *failures = zip(*margins, strict=True)
    hi = kth(passes, k) - 1
    lo = max((sorted(column)[k - 1] for column in failures), default=0)
    return (lo, hi) if lo <= hi else None


@dataclass(frozen=True)
class Outcome:
    mask: int
    level: int
    cost: int
    full_cost: int
    observations: int
    veto: bool

    @property
    def confirmed(self):
        return self.mask if self.level >= 0 else 0


class Trial:
    """Online marginal test. The next set of observations is fixed before a new block."""

    def __init__(self, pick: pilot.Nominee, available: int, *, budget=80):
        if not pick.mask or pick.rule != "separate":
            raise ValueError("Pick one action from separate pilot votes before testing")
        self.pick = pick
        self.geometry = Geometry.from_target(pick.target)
        self.arms = tuple(pilot.subsets(pick.mask))
        self.design = grades.design(pick.executions, 1 + len(self.arms), available, budget=budget)
        self.counts = {m: [] for m in self.arms}
        self.tokens = set()
        self.cost = pick.executions
        self.invalid = False

    def bounds(self):
        n, k = self.design.n, self.design.k
        lower = {}
        upper = LAST
        for m, h in self.counts.items():
            missing = n - len(h)
            lower[m] = kth(h + [-1] * missing, k)
            upper = min(upper, kth(h + [LAST] * missing, k))
        return lower, upper

    @property
    def needed(self):
        if self.invalid or len(self.tokens) >= self.design.n:
            return ()
        lower, upper = self.bounds()
        if upper < 0:
            return ()
        return (0, self.pick.mask, *(m for m in self.arms[1:] if lower[m] < upper))

    def add(self, row: pilot.Block):
        arms = self.needed
        if not arms or row.token in self.tokens or row.token in self.pick.tokens:
            raise ValueError("Trial is closed or request was already used")
        block = row.restrict(arms)
        levels, _ = self.geometry.votes(block, self.pick.mask, arms[1:])
        for m, y in zip(arms[1:], levels, strict=True):
            self.counts[m].append(y)
        self.cost += len(arms)
        self.tokens.add(row.token)
        self.invalid = not block.valid[self.pick.mask]

    def result(self):
        if self.needed:
            raise ValueError("Confirmation is incomplete")
        lower, upper = self.bounds()
        if not self.invalid and upper != min(lower.values()):
            raise ValueError("Unresolved completion")
        return Outcome(
            self.pick.mask,
            -1 if self.invalid else upper,
            self.cost,
            self.pick.executions + (len(self.arms) + 1) * self.design.n,
            len(self.tokens),
            self.invalid,
        )


def dense(geometry, mask, rows, k, matched=False):
    if len({r.token for r in rows}) != len(rows) or not rows:
        raise ValueError("Expected distinct matched observations")
    if any(not r.valid[mask] for r in rows):
        return -1
    return level([geometry.votes(row, mask)[0] for row in rows], k, matched)
