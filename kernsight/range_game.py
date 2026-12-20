"""Finite-sample sign counts for searching nested goals under randomized reversal.

No benchmark code or fitted parameters. See docs/order-range-proof.md for
the targets, information before each coin, and distinction between an
attainable counterexample and an envelope for many conditions.
"""

from __future__ import annotations

from functools import cache
from itertools import combinations_with_replacement, groupby, product
from math import comb


def _check(n, k):
    if type(n) is not int or type(k) is not int or not 0 < n // 2 + 1 <= k <= n:
        raise ValueError("Need a positive horizon and a strict majority cutoff")


def split_bound(n, counts, base=None):
    """Upper counts by number h of favorable orientations on that column.

    'counts' maps the required visible count to the number of tested
    radii at that price. 'base' can add the sign slices of nominal tests.
    """
    if type(n) is not int or n < 1:
        raise ValueError("Invalid horizon")
    for k, num in counts.items():
        _check(n, k)
        if type(num) is not int or num < 0:
            raise ValueError("Invalid multiplicity")
    prior = (0,) * (n + 1) if base is None else tuple(base)
    if len(prior) != n + 1 or any(
        type(v) is not int or not 0 <= v <= comb(n, i) for i, v in enumerate(prior)
    ):
        raise ValueError("Invalid nominal counts")
    return tuple(
        min(
            comb(n, h),
            b + sum(num * comb(n, h - (2 * k - n)) for k, num in counts.items() if h >= 2 * k - n),
        )
        for h, b in enumerate(prior)
    )


def nominal(n, k, opposite):
    """Maximize the two nominal errors separately in each sign stratum.

    Orient '1' toward the larger endpoint. A nominal (0,1) pair in
    that order is impossible. Optimizing after conditioning on the
    sign total relaxes the information constraint, giving an upper
    bound even when the maxima require different policies.
    """
    _check(n, k)
    if type(opposite) is not int or not k <= opposite <= n + 1:
        raise ValueError("Invalid opposite cutoff")

    @cache
    def visit(r, h, s, t):
        if h < 0 or h > r or s + r < k:
            return 0
        if not r:
            return int(s + t <= n or s >= opposite and t <= n // 2)
        return max(
            visit(r - 1, h - 1, s + x, t + y) + visit(r - 1, h, s + y, t + x)
            for x, y in ((1, 1), (1, 0), (0, 0))
        )

    result = tuple(visit(n, h, 0, 0) for h in range(n + 1))
    visit.cache_clear()
    return result


def example(bits, k):
    """Adaptive pair of integer endpoints at each node, before the next sign.

    Uses exactly binom(n,2k-n) choices of radius numbered 0..M-1.
    A zero-length prefix of the ordered grid has endpoint -1.
    Return observed and opposite endpoints. The final branch may be
    impossible to win, but still generates the remaining potentials.
    """
    n = len(bits)
    _check(n, k)
    if any(type(x) is not int or x not in (0, 1) for x in bits):
        raise ValueError("Need an orientation bit per row")
    d = 2 * k - n
    left, right = 0, comb(n, d) - 1
    same_yes = same_no = n - k
    result = []
    for i, bit in enumerate(bits):
        r = n - i
        if d > r or left > right:
            result.append((-1, -1))
            continue
        if not d:
            e = right if same_yes else -1
            result.append((e, e))
            if same_yes:
                same_yes -= 1
            continue
        assert right - left + 1 == comb(r, d) and r == d + same_yes + same_no
        if same_yes:
            # If the lower value is observed, retain the lower subinterval.
            low = left + comb(r - 1, d) - 1
            high = right
            if bit:
                left = low + 1
            else:
                right = low
                same_yes -= 1
        else:
            # If the lower value is observed, retain the upper subinterval.
            low = left - 1
            high = left + comb(r - 1, d - 1) - 1
            if bit:
                right = high
            else:
                left = high + 1
                same_no -= 1
        result.append((high, low) if bit else (low, high))
        d -= bit
    return tuple(result)


@cache
def _moves(groups):
    """Quotient by identical columns and simultaneous interchange of coin faces."""
    options = [combinations_with_replacement(range(4), size) for size in groups]
    choices = []
    for side in product(*options):
        diff = (g.count(2) - g.count(3) for g in side)
        if next((d for d in diff if d), 0) < 0:
            continue
        labels = tuple(z for g in side for z in g)
        # 0 = both pass, 1 = neither passes, 2 = only heads, 3 = only tails.
        fail_l = int(any(z in (1, 3) for z in labels))
        fail_r = int(any(z in (1, 2) for z in labels))
        choices.append((labels, fail_l, fail_r))
    return tuple(choices)


def joint_count(n, k, opposite, joint, columns):
    """Upper count for nominal tests plus a co-witness range.

    Bad expansion implies both at least 'joint' visible rows passing
    every nominal test and at least 2*joint-n favorable orientations
    where the visible nominal row passes all tests. This larger event is
    tested together with the original nominal errors. The original
    records need not reveal the favorable orientations.
    """
    _check(n, k)
    if (
        type(opposite) is not int
        or not k <= opposite <= n + 1
        or type(joint) is not int
        or not k <= joint <= n
        or type(columns) is not int
        or columns < 1
    ):
        raise ValueError("Invalid reversal design")
    limit = opposite - k
    margin = n // 2 - (n - k)

    @cache
    def visit(r, state, g, e, strong):
        # a visible failures left, b combined failures still needed in a column.
        # g failed nominal whole rows allowed, e non-favorable signs allowed.
        best = 0
        mult = tuple(len(tuple(group)) for _, group in groupby(state))
        for actions, fl, fr in _moves(mult):
            left = []
            right = []
            for (a, b), z in zip(state, actions, strict=True):
                if z < 2:
                    left.append((a - z, b - 2 * z))
                    right.append((a - z, b - 2 * z))
                else:
                    left.append((a - int(z == 3), b - 1))
                    right.append((a - int(z == 2), b - 1))
            # If both orientations pass every column, the nominal states
            # coincide. Either face may be declared better, so use tails.
            x = simplify(r - 1, left, g - fl, e - int(fl or not fr), strong)
            y = simplify(r - 1, right, g - fr, e - fr, strong)
            best = max(best, x + y)
            if best == 1 << r:
                break
        return best

    def simplify(r, state, g, e, strong):
        if any(a < 0 for a, _ in state):
            return 0
        if min(g, e) < 0:
            g = e = -1
        if e >= r:
            return 1 << r
        strong = strong and all(a >= limit for a, _ in state)
        keep = []
        for a, b in state:
            other = b - margin - a
            if b <= 2 * min(a, r) or strong and other <= min(a - limit, r):
                return 1 << r
            if b > r + min(a, r) and (not strong or other > r):
                continue
            keep.append((a, b))
        if not keep:
            return sum(comb(r, i) for i in range(e + 1))
        return visit(r, tuple(sorted(keep)), g, e, strong)

    value = simplify(n, ((n - k, n),) * columns, n - joint, 2 * (n - joint), opposite <= n)
    visit.cache_clear()
    return value
