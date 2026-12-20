from fractions import Fraction
from itertools import product

import pytest

from kernsight import priority, priority_game
from scripts import priority_tree


def literal(n, k, b, pref, grid):
    """Small unpruned tree. A face is a vector of observed successes."""
    faces = [(*v, q) for v in product((0, 1), repeat=b) for q in range(int(all(v)) + 1)]

    def visit(visible, other, good):
        if len(visible) == n:
            s = [sum(x) for x in zip(*visible, strict=True)]
            t = [sum(x) for x in zip(*other, strict=True)]
            if min(s[:-1]) < k:
                return 0
            false = [u + v <= n for u, v in zip(s, t, strict=True)]
            a = any(false[:-1])
            z = min(s[:-1]) == n and 2 * min(t[:-1]) <= n
            p = s[-1] >= pref and false[-1]
            q = sum(all(row[:-1]) for row in visible) >= grid and good >= 2 * grid - n
            return int(a or z or p or q)
        best = 0
        for x, y in product(faces, repeat=2):
            left = (all(x[:-1]), x[-1]) >= (all(y[:-1]), y[-1])
            best = max(
                best,
                visit(visible + [x], other + [y], good + (left and all(x[:-1])))
                + visit(visible + [y], other + [x], good + (not left and all(y[:-1]))),
            )
        return best

    return visit([], [], 0)


@pytest.mark.parametrize("n,b", [(1, 2), (2, 2), (3, 2), (4, 1)])
def test_small_tree(n, b):
    for grid in range(n // 2 + 1, n + 1):
        for k, pref in product(range(n // 2 + 1, grid + 1), repeat=2):
            assert priority_game.count(n, k, b, pref, grid) == literal(n, k, b, pref, grid)


def test_invalid():
    for j in [0, True, -1, 2001, 2.5, None]:
        with pytest.raises(ValueError):
            priority.Priority(j)
    for d in [(3, 2, 0, 2, 3), (3, 2, 1, 3, 2), (3, 3, 1, 2, 2), (3, 2, 1, 1, 3)]:
        with pytest.raises(ValueError):
            priority_game.count(*d)
    with pytest.raises(ValueError):
        priority.Priority(500).endpoint(8, 3, [500] * 12)
    with pytest.raises(ValueError):
        priority.price(7)


def test_design():
    v = priority.Priority(501)
    assert v.cutoff(8, 1) == 20 and v.cutoff(16, 1) == 22
    assert v.cutoff(24, 4) == 11 and v.cutoff(24, 5) == 12
    assert v.cutoff(24, 8) == 13 and v.cutoff(24, 9) == 12
    assert v.cutoff(16, 15) == 12 and v.cutoff(16, 16) == 13
    assert v.cutoff(8, 16) == 11 and v.cutoff(8, 17) == 11
    assert priority.price(8) == Fraction(3326845, 1 << 26)
    assert v.endpoint(8, 1, [540] * 20 + [21] * 6) == 501
    assert v.endpoint(8, 1, [540] * 21 + [21] * 5) == 540


def test_cross_check():
    proof = {"pair_counts": {"11_3": 300, "11_4": 392, "12_4": 150}}
    text = "11 3 300 7 81\n12 4 150 6 289\n11 4 392 7 289"
    assert priority_tree.compare(text, proof)["11_3"]["branches"] == 81
    with pytest.raises(ArithmeticError):
        priority_tree.compare(text.replace("300", "301"), proof)
    with pytest.raises(ValueError):
        priority_tree.compare(text.replace("289", "290"), proof)
    with pytest.raises(ValueError):
        priority_tree.compare(text.split("\n")[0], proof)
    with pytest.raises(ValueError):
        priority_tree.compare(text + "\n" + text, proof)
