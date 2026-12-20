"""Read the pair-required region from deliberately incomplete counters.

Only for an already accepted complete two-edit report. A summary does
not supply the votes or vetoes needed for a new approval. See
docs/counters.md for assumptions, exact distances and sharp examples.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from . import deadlines

FORMATS = ("separate", "linked", "pairs")


def _count(x: int, a: int, b: int):
    return type(x) is int and a <= x <= b


def _stages(mask: int):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


def _settings(n, hits, misses):
    if (
        type(n) is not int
        or n < 1
        or not _count(hits, 1, n)
        or not _count(misses, 1, n)
        or hits + misses <= n
    ):
        raise ValueError("Counts must be attainable with disjoint acceptance regions")


def distances(n: int, hits: int, misses: int) -> dict[str, int]:
    """Sharp in width four. Positive distances require a complete pair approval."""
    _settings(n, hits, misses)
    r = hits + misses - n
    delta = 2 * hits + misses - 2 * n
    if delta <= 0:
        raise ValueError("Need two hit counts and one miss count to exceed twice n")
    return dict(zip(FORMATS, ((delta + 1) // 2, delta, r), strict=True))


@dataclass(frozen=True)
class Summary:
    """Job, stages in order, then optional pairs in combinations(range(d),2) order.

    Field values may be corrupted, subject to known count-wise absolute errors
    and clipping into [0,n]. The two rows need no ordering by arm or validity.
    """

    n: int
    width: int
    mode: str
    arms: tuple[tuple[int, ...], tuple[int, ...]]

    def __post_init__(self):
        if (
            type(self.n) is not int
            or self.n < 1
            or type(self.width) is not int
            or self.width < 2
            or self.mode not in FORMATS
        ):
            raise ValueError("Bad summary dimensions or mode")
        d = self.width
        size = 1 + d + (d * (d - 1) // 2 if self.mode == "pairs" else 0)
        if (
            type(self.arms) is not tuple
            or len(self.arms) != 2
            or any(
                type(row) is not tuple
                or len(row) != size
                or any(not _count(v, 0, self.n) for v in row)
                for row in self.arms
            )
        ):
            raise ValueError("Need exactly two complete counter rows")

    def _pair(self, i, j):
        # Before row i there are (d-1) + ... + (d-i) pair counters.
        return self.width + 1 + i * (2 * self.width - i - 1) // 2 + j - i - 1

    def score(self, mask: int) -> int:
        """Largest threshold consistent with the decoder calling for one edit."""
        if not _count(mask, 0, (1 << self.width) - 1):
            raise ValueError("Unknown stage")
        idx = tuple(_stages(mask))
        a, b = self.arms
        if self.mode != "pairs":
            return max(min([row[0], *(row[i + 1] for i in idx)]) for row in (a, b))
        # For every subchoice through size two some singleton must be possible.
        best = max(a[0], b[0])
        for i in idx:
            best = min(best, max(a[i + 1], b[i + 1]))
        for i, j in combinations(idx, 2):
            z = self._pair(i, j)
            best = min(best, max(a[z], b[z]))
        return best

    def requires_both(self, mask: int, hits: int, error: int = 0) -> bool:
        """Decode at count + error. Exact under the promise and distance bound."""
        if not _count(hits, 1, self.n) or not _count(error, 0, self.n):
            raise ValueError("Invalid threshold or error bound")
        return self.score(mask) + error < hits


def summarize(panel: deadlines.Panel, mode: str, radius: int = 0) -> Summary:
    """Retain no stage identities across requests or linkages across arms."""
    if not isinstance(panel, deadlines.Panel) or panel.rule.default.bit_count() != 2:
        raise ValueError("Expected a paired panel")
    if mode not in FORMATS or not _count(radius, 0, 2000):
        raise ValueError("Unknown format or radius")
    d = panel.rule.width

    def counters(arm):
        valid = [x for x in panel.observed[arm] if x is not None]
        good = [x for x in valid if x.job >= radius]
        use = valid if mode == "separate" else good
        bits = [sum(1 << j for j, x in enumerate(use) if x.stages[i] >= radius) for i in range(d)]
        counts = [len(good), *(z.bit_count() for z in bits)]
        if mode == "pairs":
            counts.extend((x & y).bit_count() for x, y in combinations(bits, 2))
        return tuple(counts)

    a, b = (arm for arm in panel.arms if arm != panel.rule.default)
    return Summary(panel.n, d, mode, (counters(a), counters(b)))


def forces(rule: deadlines.Rule):
    """Yield exactly the minimal choices requiring both under at most two labels."""
    if not isinstance(rule, deadlines.Rule) or rule.default.bit_count() != 2 or len(rule.cases) > 2:
        raise ValueError("Expected a pair with at most two maximal labels")
    if not rule.cases:
        yield 0
        return
    a = rule.cases[0][0]
    b = a if len(rule.cases) == 1 else rule.cases[1][0]
    for i in _stages(rule.all ^ (a | b)):
        yield 1 << i
    for i in _stages(a & ~b):
        for j in _stages(b & ~a):
            yield (1 << i) | (1 << j)


def first_error(summary: Summary, rule: deadlines.Rule, hits: int) -> int:
    """Least per-field error allowing any decoder mistake against a trusted rule.

    Uses the uncorrupted fields. The worst observation adds the error to
    every count (up to n). The decoder then allows a further increase by the
    same amount. No claim is made about the best decoder on this instance.
    """
    if (
        not isinstance(summary, Summary)
        or not _count(hits, 1, summary.n)
        or not isinstance(rule, deadlines.Rule)
        or summary.width != rule.width
    ):
        raise ValueError("Incompatible summary, target or threshold")
    if any(summary.score(label) < hits for label, _ in rule.cases):
        raise ValueError("Missing support for a certified label")
    gap = hits - max(summary.score(f) for f in forces(rule))
    return max(0, (gap + 1) // 2)
