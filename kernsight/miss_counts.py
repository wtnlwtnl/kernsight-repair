"""Check a specified two-edit rule through aggregate miss counts.

For each arm one label is tested in full. A crossing between labels
may need more than individual stage counts. Query only the necessary
joint counts at a trusted aggregator. No row identifiers leave it.
This interface and its cost model are explained in docs/counters.md.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from itertools import chain

from . import counters, deadlines


@dataclass(frozen=True)
class Table:
    """Trusted aggregate service for one arm at the easy corner.

    valid and job count valid rows and valid job misses. single[i] counts
    valid misses when deadline i is required (job included). query(i,j)
    supplies valid misses requiring both. All must use exactly the same
    underlying rows. Structural checks here cannot establish provenance.
    """

    valid: int
    job: int
    single: tuple[int, ...]
    query: Callable[[int, int], int]

    def __post_init__(self):
        if (
            type(self.valid) is not int
            or self.valid < 0
            or not counters._count(self.job, 0, self.valid)
            or type(self.single) is not tuple
            or len(self.single) < 2
            or any(not counters._count(x, self.job, self.valid) for x in self.single)
            or not callable(self.query)
        ):
            raise ValueError("Impossible marginal counts")


@dataclass(frozen=True)
class Crossing:
    """Test the conjunction of one deadline from each side of two labels.

    The arm has already hit on the whole first label on at least h rows.
    first and second contain only the deadlines exclusive to their labels.
    """

    table: Table
    h: int
    first: tuple[int, ...]
    second: tuple[int, ...]

    def __post_init__(self):
        if not isinstance(self.table, Table) or not counters._count(self.h, 1, self.table.valid):
            raise ValueError("Need a valid passing label")
        if any(type(x) is not tuple or not x for x in (self.first, self.second)):
            raise ValueError("Use two nonempty groups")
        both = self.first + self.second
        if (
            any(not counters._count(i, 0, len(self.table.single) - 1) for i in both)
            or len(set(both)) != len(both)
            or any(self.table.single[i] + self.h > self.table.valid for i in self.first)
        ):
            raise ValueError("Incompatible stage sets or marginal counts")

    @property
    def interval(self):
        t = self.table
        x = min(t.single[i] for i in self.first)
        y = min(t.single[i] for i in self.second)
        return max(x, y), min(t.valid, x + y - t.job)

    @property
    def direct_calls(self):
        return len(self.first) * len(self.second)

    @property
    def basis_limit(self):
        # On hard hits at the whole first label none of its stages fails.
        return min(len(self.first), self.table.valid - self.table.job - self.h)

    @property
    def budget(self):
        r = self.basis_limit
        return r * (len(self.first) + len(self.second)) - r * (r + 1) // 2

    def _both(self, i, j):
        t = self.table
        v = t.query(i, j)
        if not counters._count(
            v, max(t.single[i], t.single[j]), min(t.valid, t.single[i] + t.single[j] - t.job)
        ):
            raise ValueError("Inconsistent pair counter")
        return v

    def direct(self):
        return min(self._both(i, j) for i in self.first for j in self.second)

    def basis(self) -> BasisResult:
        """Compute all crossing counts from products with a column basis.

        Maintain an exact inverse Gram matrix. Coordinates for earlier
        columns implicitly have zero suffixes when the basis grows.
        """
        t = self.table
        witnesses = []
        representations = {}
        inverse = []
        calls = 0

        def products(i):
            nonlocal calls
            calls += len(witnesses)
            return [t.single[i] + t.single[j] - t.job - self._both(i, j) for j in witnesses]

        for i in self.first:
            g = products(i)
            coeff = [_dot(row, g) for row in inverse]
            resid = t.single[i] - t.job - _dot(coeff, g)
            if resid < 0 or resid > 0 and len(witnesses) >= self.basis_limit:
                raise ValueError("Rank inconsistent with label and counters")
            if not resid:
                representations[i] = coeff
                continue
            w = [-x / resid for x in coeff]
            inverse = [
                [a - b * y for a, y in zip(row, w, strict=True)] + [x]
                for row, b, x in zip(inverse, coeff, w, strict=True)
            ]
            inverse.append([*w, 1 / resid])
            representations[i] = [0] * len(witnesses) + [1]
            witnesses.append(i)

        # Equal basis coordinates imply equal columns. On the opposite side
        # only the projected products and marginal enter the calculation.
        # Keep all queries, but do the arithmetic once per distinct profile.
        r = len(witnesses)
        left = {
            (t.single[i], tuple(coeff) + (0,) * (r - len(coeff)))
            for i, coeff in representations.items()
        }
        right = {(t.single[j], tuple(products(j))) for j in self.second}
        worst = t.valid
        for single_j, g in right:
            for single_i, coeff in left:
                v = single_i + single_j - t.job - _dot(coeff, g)
                if (
                    v.denominator != 1
                    or v < max(single_i, single_j)
                    or v > min(t.valid, single_i + single_j - t.job)
                ):
                    raise ValueError("Impossible reconstructed counter")
                worst = min(worst, int(v))
        if calls > r * (len(self.first) + len(self.second)) - r * (r + 1) // 2:
            raise ArithmeticError("Exceeded rank bound")
        return BasisResult(worst, calls, r)


def _dot(a, b):
    return sum((x * y for x, y in zip(a, b, strict=True)), Fraction(0))


@dataclass(frozen=True)
class BasisResult:
    minimum: int
    calls: int
    rank: int


@dataclass(frozen=True)
class Decision:
    """Result of checking a single, already specified rule at a fixed level."""

    status: str
    passed: bool
    queries: int = 0

    @property
    def decided_by_margins(self):
        return self.status != "ambiguous"


def resolve(crossings: tuple[Crossing, ...], misses: int) -> Decision:
    """Never query joint miss counts if the first summaries determine approval."""
    if not crossings or type(misses) is not int or misses < 1:
        raise ValueError("Positive miss requirement and crossings required")
    if any(x.interval[1] < misses for x in crossings):
        return Decision("upper-fail", False)
    uncertain = [x for x in crossings if x.interval[0] < misses]
    if not uncertain:
        return Decision("lower-pass", True)
    calls = 0
    for x in uncertain:
        if x.direct_calls <= x.budget:
            required = x.direct()
            calls += x.direct_calls
        else:
            measured = x.basis()
            required = measured.minimum
            calls += measured.calls
        if required < misses:
            return Decision("ambiguous", False, calls)
    return Decision("ambiguous", True, calls)


def _service(panel, arm, radius):
    # This local adapter models the aggregator. Only queries invoke the
    # paired-stage comparison. No stage pair counts are precomputed.
    def both(i, j):
        return panel.misses(arm, (1 << i) | (1 << j), radius)

    return Table(
        sum(t is not None for t in panel.observed[arm]),
        panel.misses(arm, 0, radius),
        tuple(panel.misses(arm, 1 << i, radius) for i in range(panel.rule.width)),
        both,
    )


def prepare(panel: deadlines.Panel, hits: int, misses: int, radius: int = 0):
    """Return a terminal Decision or two residual crossing problems."""
    if (
        not isinstance(panel, deadlines.Panel)
        or panel.rule.default.bit_count() != 2
        or not counters._count(radius, 0, 2000)
    ):
        raise ValueError("Require a pair and a supported radius")
    counters._settings(panel.n, hits, misses)
    rule = panel.rule
    S = rule.default
    labels = rule.cases
    if len({a for _, a in labels}) != len(labels):
        if 2 * hits + misses <= 2 * panel.n:
            raise ValueError("Need the stronger voting margin for a repeated arm")
        return Decision("repeated", False)
    for d, a in chain(((rule.all, S),), labels):
        if not panel.good[a] or panel.hits(a, d, radius) < hits:
            return Decision("veto-or-hit", False)
    arms = [a for a in panel.arms if a != S]
    if not labels:
        ok = all(panel.misses(a, 0, radius) >= misses for a in arms)
        return Decision("job", ok)
    left = labels[0][0]
    right = labels[-1][0]
    missing = tuple(counters._stages(rule.all ^ (left | right)))
    tables = {a: _service(panel, a, radius) for a in arms}
    if any(t.single[i] < misses for t in tables.values() for i in missing):
        return Decision("singleton", False)
    if len(labels) == 1:
        return Decision("singleton", True)
    x = tuple(counters._stages(left & ~right))
    y = tuple(counters._stages(right & ~left))
    return (Crossing(tables[labels[0][1]], hits, x, y), Crossing(tables[labels[1][1]], hits, y, x))


def check(panel: deadlines.Panel, hits: int, misses: int, radius: int = 0) -> Decision:
    raw = prepare(panel, hits, misses, radius)
    return raw if isinstance(raw, Decision) else resolve(raw, misses)
