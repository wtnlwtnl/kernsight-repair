"""Independent enumeration of balanced assignments and adjusted comparisons."""

from collections import Counter
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path

import pytest


@pytest.fixture
def order(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import rank_order

    return rank_order


@pytest.mark.parametrize("n", [2, 4, 6])
def test_assignments(order, n):
    choices = list(combinations(range(n), n // 2))
    for signs in product((-1, 0, 1), repeat=n):
        ref = Counter(sum(v if j in idx else -v for j, v in enumerate(signs)) for idx in choices)
        assert order.balanced(signs) == ref


def test_controls_and_bad_input(order):
    assert order.holm({"a": Fraction(1, 100), "b": Fraction(13, 1000), "c": Fraction(3, 4)}) == {
        "a": Fraction(3, 100),
        "b": Fraction(3, 100),
        "c": Fraction(3, 4),
    }
    for bad in [[], [0], [1, 2], [True, 1]]:
        with pytest.raises(ValueError):
            order.balanced(bad)
    blocks = [(row, dict.fromkeys(row, True)) for _, row in order.live.schedule()]
    for a, b in combinations(order.live.METHODS, 2):
        assert order.contrast(blocks, a, b)["p"] == "1"
    with pytest.raises(ValueError):
        order.contrast(blocks[1:], "two", "rank")
