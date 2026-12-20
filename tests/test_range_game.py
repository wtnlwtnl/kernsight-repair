"""Small response trees, independent of column reduction and sign-count bounds."""

from functools import cache
from itertools import product
from math import comb

import pytest

from kernsight import order_game as fixed
from kernsight import range_game as game
from scripts import order_range_proof as proof


def direct(n, k, l, K, B):
    vectors = list(product((0, 1), repeat=B))

    @cache
    def best(r, s, t, c, h):
        if not r:
            base = min(s) >= k and min(x + y for x, y in zip(s, t)) <= n
            unseen = min(s) >= l and min(t) <= n // 2
            extra = c >= K and h >= 2 * K - n
            return int(base or unseen or extra)

        def next_value(x, y, plus):
            return best(
                r - 1,
                tuple(a + b for a, b in zip(s, x)),
                tuple(a + b for a, b in zip(t, y)),
                c + all(x),
                h + int(plus and all(x)),
            )

        return max(
            next_value(x, y, first) + next_value(y, x, not first)
            for x, y in product(vectors, repeat=2)
            for first in (0, 1)
        )

    value = best(n, (0,) * B, (0,) * B, 0, 0)
    best.cache_clear()
    return value


@pytest.mark.parametrize("n,B", [(1, 2), (2, 2), (3, 2), (3, 1), (4, 1), (5, 1)])
def test_game(n, B):
    for k in range(n // 2 + 1, n + 1):
        for K in range(k, n + 1):
            for l in range(k, n + 2):
                assert game.joint_count(n, k, l, K, B) == direct(n, k, l, K, B)


def scan(n, cutoffs):
    """True maximum over every pair of ordered endpoint ranks at each node."""
    ranks = list(range(-1, len(cutoffs)))

    @cache
    def recur(r, observed, other):
        if not r:
            return int(
                any(
                    sum(v >= i for v in observed) >= cut
                    and sum(v >= i for v in observed + other) <= n
                    for i, cut in enumerate(cutoffs)
                )
            )

        def step(x, y):
            return recur(r - 1, tuple(sorted(observed + (x,))), tuple(sorted(other + (y,))))

        return max(step(x, y) + step(y, x) for x, y in product(ranks, repeat=2) if y <= x)

    value = recur(n, (), ())
    recur.cache_clear()
    return value


def test_two_prices_and_selecting_after_observing():
    for n in range(2, 6):
        for k in range(n // 2 + 1, n + 1):
            for prices in ((k, k), (k, n), (n, k)):
                risk = scan(n, prices)
                costs = {j: prices.count(j) for j in set(prices)}
                assert risk <= sum(game.split_bound(n, costs))
    assert scan(3, (2, 2)) > scan(3, (2,))


def test_exact_bound_and_nonanticipation():
    for n in range(1, 9):
        for k in range(n // 2 + 1, n + 1):
            observations = {}
            count = 0
            for bits in product((0, 1), repeat=n):
                pairs = game.example(bits, k)
                for i, pair in enumerate(pairs):
                    template = pair if bits[i] else pair[::-1]
                    assert observations.setdefault(bits[:i], template) == template
                r = sorted([x for x, _ in pairs], reverse=True)[k - 1]
                bad = r >= 0 and sum((x >= r) + (y >= r) for x, y in pairs) <= n
                assert bad == (sum(bits) >= 2 * k - n)
                count += bad
            levels = comb(n, 2 * k - n)
            assert sum(game.split_bound(n, {k: levels})) == count
            assert sum(game.split_bound(n, {k: levels - 1})) < count
            assert sum(game.split_bound(n, {k: 1})) == fixed.single(n, k) * (1 << n)


def test_counterexample():
    d = proof.counterexample()
    assert (d["fixed"], d["adaptive"], d["grid"], d["leaves"]) == (106, 1093, 715, 8192)


def test_nominal_slices():
    for n in range(1, 10):
        for k in range(n // 2 + 1, n + 1):
            assert game.nominal(n, k, n + 1) == game.split_bound(n, {k: 1})
            for l in range(k, n + 1):
                assert sum(game.nominal(n, k, l)) >= fixed.exact_count(n, k, 1, strong=l)
            # Any extra average cutoff with 2*K-n >= k costs no extra leaves.
            K = (n + k + 1) // 2
            price = sum(game.split_bound(n, {K: 100000}, game.split_bound(n, {k: 1})))
            assert price == fixed.single(n, k) * (1 << n)


def test_invalid_slices():
    for args in [
        (True, {}),
        (3, {1: 1}),
        (4, {4: -1}),
        (3, {3: True}),
        (5, {}, [0]),
        (2, {}, [1, 3, 1]),
    ]:
        with pytest.raises(ValueError):
            game.split_bound(*args)
    for args in [(2, 2, 1, 2, 1), (2, 2, 2, 1, 1), (4, 3, 3, 5, 2), (4, 3, 3, 3, 0)]:
        with pytest.raises(ValueError):
            game.joint_count(*args)
    with pytest.raises(ValueError):
        game.example((True, 0, 1), 2)
    with pytest.raises(ValueError):
        game.nominal(4, 3, 2)
