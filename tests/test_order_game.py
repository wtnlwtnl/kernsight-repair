"""Independent uncompressed games and direct counts on short paths."""

from fractions import Fraction
from functools import cache
from itertools import product
from math import comb

import pytest

from kernsight import order_game as game


def raw_game(n, k, width, other):
    """No state deletion, early verdict, coin symmetry or column equivalence."""
    patterns = list(product((0, 1), repeat=width))
    actions = list(product(patterns, repeat=2))

    def more(current, add):
        return tuple(a + b for a, b in zip(current, add, strict=True))

    @cache
    def visit(r, x, y):
        if not r:
            weak = min(x) >= k and any(a + b <= n for a, b in zip(x, y, strict=True))
            strong = other is not None and min(x) >= other and min(y) <= n // 2
            return int(weak or strong)
        return max(
            visit(r - 1, more(x, h), more(y, t)) + visit(r - 1, more(x, t), more(y, h))
            for h, t in actions
        )

    start = (0,) * width
    return visit(n, start, start)


def test_reflection_matches_explicit_paths():
    for n in range(10):
        for d in range(1, n + 2):
            count = sum(
                max(sum(path[:i]) for i in range(n + 1)) >= d for path in product((-1, 1), repeat=n)
            )
            assert game.crossing(n, d) == Fraction(count, 1 << n)


@pytest.mark.parametrize("width,n", [(1, 1), (1, 5), (1, 8), (2, 2), (2, 3), (2, 4), (3, 2)])
def test_direct_game(width, n):
    for k in range(n // 2 + 1, n + 1):
        for m in [None, *range(k, n + 1)]:
            assert game.exact_count(n, k, width, strong=m) == raw_game(n, k, width, m)


def test_single_closed_forms():
    for n in range(1, 15):
        for k in range(n // 2 + 1, n + 1):
            assert game.exact(n, k, 1) == game.single(n, k)
            # At the same cutoff opposite success and observed success
            # imply the average. False average implies false opposite.
            assert game.exact(n, k, 1, strong=k) == game.single(n, k, opposite=True)


def test_fully_shared_unanimity():
    for n in range(1, 8):
        for b in (1, 2, 3):
            assert game.exact(n, n, b) == Fraction(1, 1 << n)
            assert game.exact(n, n, b, strong=n) == Fraction(1, 1 << ((n + 1) // 2))


def test_adaptation_is_material():
    a = Fraction(1, 20)
    for n, k in [(13, 10), (26, 18)]:
        assert Fraction(sum(comb(n, h) for h in range(k, n + 1)), 1 << n) < a
        assert game.single(n, k) > a
    assert game.single(13, 12, opposite=True) < a
    assert game.exact(13, 12, 2, strong=12) > a
    assert game.elementary(13, 13, 9, opposite=True) == Fraction(1, 128)


def test_tied_error_budget():
    d = game.design(26, 1)
    assert d.risk == Fraction(2535095, 1 << 26)
    assert d.average == 19 and d.opposite == 22
    assert game.single(26, 19) + game.single(26, 22, opposite=True) > Fraction(1, 20)
    p = game.design(13, 4)
    assert p.risk == Fraction(392, 8192)
    assert game.elementary(13, 11, 4) > Fraction(1, 20)
    assert p.level((10, 11, 12, 13)) == 0
    assert p.level((11, 11, 12, 13)) == 1
    assert p.level((13,) * 4) == 2
    assert game.design(13, 3).risk == Fraction(300, 8192)
    assert game.design(13, 10).risk == Fraction(214, 8192)


def test_invalid_designs():
    for t in [(13, 0), (13, 2), (13, 11), (26, 2), (0, 1), (True, 1), (26, True), (26.0, 1)]:
        with pytest.raises(ValueError):
            game.design(*t)
    for t in [(-1, 1), (True, 1), (1, 0)]:
        with pytest.raises(ValueError):
            game.crossing(*t)
    for t in [5, 14, False]:
        with pytest.raises(ValueError):
            game.exact(13, 11, 2, strong=t)
    d = game.design(13, 5)
    for c in [(-1,) * 5, (12,) * 4, (14,) * 5, (True,) * 5]:
        with pytest.raises(ValueError):
            d.level(c)
