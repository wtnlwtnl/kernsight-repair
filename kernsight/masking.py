"""How often can a job pass while one of its tests fails its budget?

Only marginal observations, without row keys. Durations are integer
nanoseconds. A budget uses a fixed empirical median as its reference.
See docs/cppperf.md for the population and scope of the calculation.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction


def _times(values):
    if not values or any(type(t) is not int or t <= 0 for t in values):
        raise ValueError("Clocks must be positive integer nanoseconds")


def _twice_median(values, missing=0):
    """Pad on the right with arbitrarily large times, without using float infinity."""
    a = sorted(values)
    n = len(a) + missing
    if n // 2 >= len(a):
        raise ValueError("Too few observations for a finite upper median")
    return a[(n - 1) // 2] + a[n // 2]


def no_saving(eligible, reference):
    """Count range for eligible candidate rows compared with all reference rows.

    A pair counts if restoring the reference does not save strictly over
    20% of the candidate time. Each vector is used without replacement.
    Rows ineligible for the whole budget can absorb any unused reference.
    """
    if len(eligible) > len(reference):
        raise ValueError("Need an entire reference vector")
    if any(type(x) is not int or x < 0 for x in (*eligible, *reference)):
        raise ValueError("Unexpected clock")
    a = sorted(4 * x for x in eligible)
    b = sorted(5 * y for y in reference)
    # To maximize strict savings, assign the smallest unused reference as
    # soon as it suffices. A larger eligible time is always at least as easy.
    savings = 0
    for x in a:
        if b[savings] < x:
            savings += 1
    # Reverse sides for the weak inequality. A tie is a non-saving.
    no_gain = 0
    for y in b:
        if no_gain < len(a) and a[no_gain] <= y:
            no_gain += 1
    return len(a) - savings, no_gain


@dataclass(frozen=True)
class Bounds:
    lower: Fraction
    upper: Fraction

    def __post_init__(self):
        if not 0 <= self.lower <= self.upper <= 1:
            raise ValueError("Invalid bounds")

    @property
    def category(self):
        if 2 * self.lower > 1:
            return "every"
        if 2 * self.upper > 1:
            return "some"
        return "none"


@dataclass(frozen=True)
class Panel:
    candidate: tuple[int, ...]
    reference: tuple[int, ...]

    def __post_init__(self):
        _times(self.candidate)
        _times(self.reference)
        if len(self.candidate) != len(self.reference):
            raise ValueError("Inconsistent vector lengths within a label")

    def reverse(self):
        return Panel(self.reference, self.candidate)


@dataclass(frozen=True)
class Hidden:
    suite: Fraction
    suite_without_saving: Bounds
    witness: str
    late: Fraction
    tests: int
    masked: Bounds
    without_saving: Bounds


def masking(
    total: Panel,
    stages: dict[str, Panel],
    *,
    job=150,
    local=150,
    clock=0,
    complete_to=None,
) -> Hidden | None:
    """Sharp over all couplings of the specified empirical distributions.

    'job' and 'local' are percentages of the reference medians. A positive
    clock shift makes every event harder. Optional completion treats missing
    test draws as on time and missing test references as arbitrarily large.
    For these transformed inputs only lower bounds are used for sensitivity.
    """
    if (
        any(type(x) is not int or x <= 0 for x in (job, local))
        or type(clock) is not int
        or clock < 0
        or complete_to is not None
        and (type(complete_to) is not int or complete_to < 1)
        or any(not isinstance(k, str) or not k for k in stages)
    ):
        raise ValueError("Invalid test names, budget or sensitivity parameters")
    ref = [max(0, x - clock) for x in total.reference]
    threshold = job * _twice_median(ref)
    eligible = [x + clock for x in total.candidate if 200 * (x + clock) <= threshold]
    n = len(total.candidate)
    job_pass = Fraction(len(eligible), n)
    old = Bounds(*(Fraction(x, n) for x in no_saving(eligible, ref)))
    late = {}
    for name, panel in stages.items():
        count = len(panel.candidate)
        if complete_to is not None and count > complete_to:
            continue
        m = complete_to or count
        limit = local * (_twice_median(panel.reference, m - count) + 2 * clock)
        misses = sum(200 * (x - clock) > limit for x in panel.candidate)
        late[name] = Fraction(misses, m)
    if not late:
        return None
    witness = min(late, key=lambda key: (-late[key], key))
    one = late[witness]
    union = sum(late.values(), start=Fraction(0))

    def overlap(lo, hi):
        return Bounds(max(Fraction(0), lo + one - 1), min(hi, union))

    return Hidden(
        job_pass,
        old,
        witness,
        one,
        len(late),
        overlap(job_pass, job_pass),
        overlap(old.lower, old.upper),
    )
