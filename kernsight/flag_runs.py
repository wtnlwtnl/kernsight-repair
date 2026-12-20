"""One alarm from an existing binary classifier and exchangeable healthy predictions.

Calibrate the wait by reference flag count. Use an explicit conditional
price for a false claim in a subsequent trial. See docs/flag-runs.md.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from itertools import pairwise
from math import comb, lcm

from . import order_range, serial

# Last two runs of flags. Only one intervening zero can be tolerated.
State = tuple[int, int]
START = (0, 0)


def schedule(mode: str = "joint") -> tuple[Fraction, ...]:
    """Use band 8 for stops before 8. In 'late' mode always confirm in band 24."""
    if mode == "alarm":
        return (Fraction(0),) * serial.HORIZON
    floors = {"joint": 8, "band16": 16, "band19": 19, "late": serial.HORIZON}
    if mode not in floors:
        raise ValueError("Unknown confirmation mode")
    return tuple(order_range.price(max(floors[mode], t)) for t in range(1, serial.HORIZON + 1))


def _advance(state: State, flag: bool, d: int, interrupted: bool) -> State | None:
    run, prior = state
    if not flag:
        return 0, run if interrupted else 0
    run += 1
    if run >= d or (interrupted and run + prior >= d + 2):
        return None
    return run, prior


def _remaining(state: State, d: int, interrupted: bool) -> int:
    run, prior = state
    return d - run - (max(0, prior - 2) if interrupted else 0)


@dataclass(frozen=True)
class Policy:
    """Delay per reference count, inclusive of the silent value horizon+1."""

    delays: tuple[int, ...]
    horizon: int
    interrupted: bool = True

    def __post_init__(self):
        if type(self.horizon) is not int or self.horizon < 1 or type(self.interrupted) is not bool:
            raise ValueError("Invalid horizon or scan")
        if (
            type(self.delays) is not tuple
            or not self.delays
            or any(type(x) is not int or not 1 <= x <= self.horizon + 1 for x in self.delays)
        ):
            raise ValueError("Invalid delay vector")

    @property
    def size(self) -> int:
        return len(self.delays) - 1


class Watch:
    """Observe live flags once, in order. Never restart on the same panel."""

    def __init__(self, reference, policy: Policy):
        bits = tuple(reference)
        if len(bits) != policy.size or any(type(x) is not bool for x in bits):
            raise ValueError("Expected the entire healthy reference panel of booleans")
        self.policy = policy
        self.delay = policy.delays[sum(bits)]
        self.state = START
        self.time = 0
        self.alarm = None

    def add(self, flag: bool) -> int | None:
        if type(flag) is not bool or self.state is None or self.time == self.policy.horizon:
            raise ValueError("Expected one Boolean within the horizon before an alarm")
        self.time += 1
        self.state = _advance(self.state, flag, self.delay, self.policy.interrupted)
        if self.state is None:
            self.alarm = self.time
        return self.alarm


def _validate(prices):
    if not prices or any(not isinstance(b, Fraction) or not 0 <= b <= 1 for b in prices):
        raise ValueError("Specify one rational conditional error price per step")
    if any(x < y for x, y in pairwise(prices)):
        raise ValueError("Prices must be nonincreasing")
    scale = lcm(*(x.denominator for x in prices))
    return scale, tuple(int(x * scale) for x in prices)


@lru_cache(maxsize=128)
def _charges(d, interrupted, scale, costs):
    """Entry h,s sums the scaled loss on h-bit words with s flags.

    Already stopped words each cost one. For a survivor the worst continuation
    is all flags. Count only live run lengths, with no padding before input 1.
    """
    n = len(costs)
    states = {(START, 0): 1}
    result = []
    for h in range(n + 1):
        healthy = [comb(h, s) * scale for s in range(h + 1)]
        new = defaultdict(int)
        for (state, s), count in states.items():
            t = h + _remaining(state, d, interrupted)
            healthy[s] -= count * (scale - (costs[t - 1] if t <= n else 0))
            if h < n:
                for bit in (False, True):
                    successor = _advance(state, bit, d, interrupted)
                    if successor is not None:
                        new[successor, s + bit] += count
        result.append(tuple(healthy))
        states = new
    return tuple(result)


def _terms(c, size, d, interrupted, scale, costs):
    weight = comb(size, c)
    for h, row in enumerate(_charges(d, interrupted, scale, costs)):
        for s, v in enumerate(row):
            if v:
                yield (h, c + s), weight * v


def envelope(policy: Policy, prices) -> dict[tuple[int, int], Fraction]:
    """Return bounds by (healthy prefix length, total reference and prefix flags)."""
    scale, costs = _validate(prices)
    if len(costs) != policy.horizon:
        raise ValueError("Incompatible confirmation calendar")
    size = policy.size
    sums = defaultdict(int)
    for c, d in enumerate(policy.delays):
        for key, term in _terms(c, size, d, policy.interrupted, scale, costs):
            sums[key] += term
    return {
        (h, k): Fraction(sums[h, k], scale * comb(size + h, k))
        for h in range(len(costs) + 1)
        for k in range(size + h + 1)
    }


class _Budget:
    def __init__(self, size, prices, interrupted, alpha):
        self.scale, self.costs = _validate(prices)
        if type(size) is not int or size < 0 or type(interrupted) is not bool:
            raise ValueError("Invalid reference size or scan")
        if not isinstance(alpha, Fraction) or not 0 <= alpha <= 1:
            raise ValueError("Expected a rational maximum error probability")
        self.n = len(self.costs)
        self.size = size
        self.interrupted = interrupted
        self.limits = {
            (h, k): self.scale * comb(size + h, k) * alpha.numerator // alpha.denominator
            for h in range(self.n + 1)
            for k in range(size + h + 1)
        }

    def _items(self, c, d):
        return _terms(c, self.size, d, self.interrupted, self.scale, self.costs)

    def _pay(self, left, c, d):
        terms = list(self._items(c, d))
        if any(term > left[key] for key, term in terms):
            return False
        for key, term in terms:
            left[key] -= term
        return True

    def shorten(self, ceilings):
        """Reserve the latest permitted alarms. Refund one count at a time."""
        left = self.limits.copy()
        if not all(self._pay(left, c, limit) for c, limit in enumerate(ceilings)):
            return None
        delays = []
        d = 1
        for c, limit in enumerate(ceilings):
            for key, term in self._items(c, limit):
                left[key] += term
            while not self._pay(left, c, d):
                d += 1
            assert d <= limit
            delays.append(d)
        return Policy(tuple(delays), self.n, self.interrupted)

    def individual(self):
        """Minimum for each count separately. This vector need not be feasible."""
        minima = []
        for d in range(1, self.n + 2):
            left = self.limits.copy()
            for c in range(self.size + 1):
                if not self._pay(left, c, d):
                    break
                if len(minima) == c:
                    minima.append(d)
        return tuple(minima)


def calibrate(size: int, prices, interrupted=True, alpha=Fraction(1, 20)) -> Policy:
    """Lexicographically first nondecreasing vector passing every price constraint.

    For each count, the least costly completion is silence at larger counts.
    A constraint cannot be repaired by adding another alarm to that completion.
    """
    budget = _Budget(size, prices, interrupted, alpha)
    return budget.shorten([budget.n + 1] * (size + 1))


def minimax(size: int, prices, interrupted=True, alpha=Fraction(1, 20)):
    """Minimize maximum excess over each count's own optimum. Break ties lexically."""
    budget = _Budget(size, prices, interrupted, alpha)
    minima = budget.individual()
    for extra in range(budget.n + 1):
        ceilings = [min(d + extra, budget.n + 1) for d in minima]
        policy = budget.shorten(ceilings)
        if policy is not None:
            return policy, minima, extra
    raise ArithmeticError("Silence should always fit")


def _choose(n, k):
    return comb(n, k) if 0 <= k <= n else 0


def stop_counts(policy: Policy, healthy, changed, h: int) -> tuple[int, ...]:
    """Exact first-alarm counts. Entry zero is silent, t>0 means stop at t.

    Each roster is (size, number of flags). Draw in independent uniform
    orders, without replacement within each roster. The denominator counts
    *full* binary roster orders, even after stopping.
    """
    m, n = policy.size, policy.horizon
    if type(h) is not int or not 0 <= h <= n:
        raise ValueError("Invalid change position")
    for (total, flags), need in ((healthy, m + h), (changed, n - h)):
        if (
            type(total) is not int
            or type(flags) is not int
            or total < need
            or not 0 <= flags <= total
        ):
            raise ValueError("Incompatible roster")
    nh, kh = healthy
    nc, kc = changed
    changed_orders = comb(nc, kc)
    stops = [0] * (n + 1)
    # Merge equivalent states from different calibration panels.
    states = {
        (d, START, c): comb(m, c) for c, d in enumerate(policy.delays) if 0 <= kh - c <= nh - m
    }
    for t in range(1, n + 1):
        if t == h + 1:
            reset = defaultdict(int)
            for (d, state, used), count in states.items():
                reset[d, state, 0] += count * _choose(nh - m - h, kh - used)
            states = reset
        new = defaultdict(int)
        remaining, flags = (nh - m - t, kh) if t <= h else (nc - t + h, kc)
        for (d, state, used), count in states.items():
            for bit in (False, True):
                rest = flags - used - bit
                if not 0 <= rest <= remaining:
                    continue
                successor = _advance(state, bit, d, policy.interrupted)
                if successor is None:
                    stops[t] += count * comb(remaining, rest) * (changed_orders if t <= h else 1)
                else:
                    new[d, successor, used + bit] += count
        states = new
    for (_, _, used), count in states.items():
        if h == n:
            stops[0] += count * _choose(nh - m - h, kh - used) * changed_orders
        else:
            stops[0] += count * _choose(nc - n + h, kc - used)
    if sum(stops) != comb(nh, kh) * changed_orders:
        raise ArithmeticError("Missing or duplicated roster orders")
    return tuple(stops)
