"""Two-deadline witnesses on a common panel with a cutoff strictly above two thirds.

A frozen assignment may be checked directly. The feasibility diagnostic is
a hindsight bound on that same panel and cannot issue a recommendation.
See docs/structure.md for the distinction.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import NamedTuple

from . import deadlines as dd
from . import ranges


class Audit(NamedTuple):
    anchor: bool
    feasible: bool
    maxima: tuple[int, ...]
    reason: str


def _bits(mask):
    while mask:
        x = mask & -mask
        yield x
        mask ^= x


def minimal_uncovered(d, masks):
    """Minimal sets not contained in any maximal label (at most two labels)."""
    if not masks:
        yield 0
    elif len(masks) == 1:
        yield from _bits(d & ~masks[0])
    elif len(masks) == 2:
        left, right = masks
        yield from _bits(d & ~(left | right))
        for a, b in product(_bits(left & ~right), _bits(right & ~left)):
            yield a | b
    else:
        raise ValueError("At most two maximal deadline sets are possible")


@dataclass(frozen=True)
class _Corner:
    job: int
    by_stage: tuple[int, ...]

    def count(self, mask):
        v = self.job
        for bit in _bits(mask):
            v &= self.by_stage[bit.bit_length() - 1]
        return v.bit_count()

    def individual(self, k):
        return sum(1 << i for i, v in enumerate(self.by_stage) if v.bit_count() >= k)


def _votes(readings, width, signed):
    job = 0
    by_stage = [0] * width
    for j, row in enumerate(readings):
        if row is None or row.job < signed:
            continue
        bit = 1 << j
        job |= bit
        for i, x in enumerate(row.stages):
            if x >= signed:
                by_stage[i] |= bit
    return _Corner(job, tuple(by_stage))


class Check:
    """Packed row votes, with the same row identities across all deadlines."""

    def __init__(self, panel: dd.Panel, k: int, radius_bp: int = 0):
        if type(k) is not int or k > panel.n or 3 * k <= 2 * panel.n:
            raise ValueError("Require a common cutoff above two thirds and at most n")
        if type(radius_bp) is not int or not 0 <= radius_bp <= ranges.GAIN:
            raise ValueError("Invalid radius")
        self.rule = panel.rule
        self.k = k
        self._smaller = panel.arms[1:]
        self._good = dict(panel.good)
        self._valid = {
            a: sum(t is not None for t in readings) for a, readings in panel.observed.items()
        }
        self._hard = {a: _votes(v, panel.rule.width, radius_bp) for a, v in panel.observed.items()}
        self._easy = (
            {a: _votes(panel.observed[a], panel.rule.width, -radius_bp) for a in self._smaller}
            if radius_bp
            else self._hard
        )
        self._available = self._hit(panel.rule.default, panel.rule.all)
        self.anchor = self._available and self._fails_smaller(panel.rule.all)

    def _hit(self, a, mask):
        return self._good[a] and self._hard[a].count(mask) >= self.k

    def _fails_smaller(self, mask):
        return all(self._valid[a] - self._easy[a].count(mask) >= self.k for a in self._smaller)

    def _outside(self, labels):
        if not self._smaller:
            return True
        return all(self._fails_smaller(j) for j in minimal_uncovered(self.rule.all, labels))

    def frozen(self):
        """Test only the plan selected on the pilot (radius 0 means all masks)."""
        if not self.anchor:
            return False
        labels = self.rule.cases
        if len({a for _, a in labels}) < len(labels):
            return False
        if any(not self._hit(a, m) for m, a in labels):
            return False
        return self._outside(tuple(m for m, _ in labels))

    def hindsight(self) -> Audit:
        """Can *any* assignment within the original proposal meet these vote counts?

        This may use the confirmation outcomes. It is a descriptive ceiling only.
        It deliberately exposes no chosen edits and cannot produce a Report.
        """
        if not self.anchor:
            return Audit(False, False, (), "proposal" if not self._available else "subset")
        if not self._smaller:
            return Audit(True, True, (), "single")
        eligible = {a: self._hard[a].individual(self.k) for a in self._smaller if self._hit(a, 0)}
        masks = set(eligible.values())
        maxima = tuple(
            sorted(m for m in masks if not any(m != n and dd.within(m, n) for n in masks))
        )
        if self.rule.all in masks or any(
            not any(self._hit(a, m) for a in eligible) for m in maxima
        ):
            return Audit(True, False, (), "joint_hits")
        if not self._outside(maxima):
            return Audit(True, False, (), "unresolved")
        return Audit(True, True, maxima, "feasible")


def level(panel: dd.Panel, k: int):
    """Endpoint for a prespecified rule. No search over alternative policies."""
    start = Check(panel, k)
    if not start.frozen():
        return 0 if start.anchor else -1
    lo, hi = 0, ranges.GAIN + 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if Check(panel, k, mid).frozen():
            lo = mid
        else:
            hi = mid
    return 1 + lo
