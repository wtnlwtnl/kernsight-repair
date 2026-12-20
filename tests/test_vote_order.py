from collections import Counter
from fractions import Fraction
from itertools import pairwise, product

import pytest

from kernsight.redraw import Ballots
from kernsight.vote_order import few_runs, holm, run_distribution, windows


def test_all_binary_strings_through_twelve():
    for n in range(1, 13):
        counts = Counter()
        for seq in product(range(2), repeat=n):
            yes = sum(seq)
            runs = 1 + sum(x != y for x, y in pairwise(seq))
            counts[yes, runs] += 1
            misses = sum((1 - x) << i for i, x in enumerate(seq))
            p = Ballots(tuple(range(n)), (0, misses))
            index, observed, p_value = few_runs(p)
            assert index == int(yes < n) and observed == runs and 0 < p_value <= 1
        for a in range(n + 1):
            assert run_distribution(n, a) == tuple(counts[a, k] for k in range(n + 1))


@pytest.mark.parametrize("circular", [True, False])
def test_windows_and_overlap(circular):
    for a, b, veto in product(range(8), repeat=3):
        p = Ballots((1, 2, 3), (a, b), veto)
        for n in range(1, 4):
            for k in range(1, n + 1):
                seq = list(range(3)) * (2 if circular else 1)
                hits = 0
                num = 3 if circular else 4 - n
                for i in range(num):
                    sampled = seq[i : i + n]
                    ok = not any((veto >> s) & 1 for s in sampled)
                    hits += ok and all(
                        sum(1 - ((f >> s) & 1) for s in sampled) >= k for f in (a, b)
                    )
                assert windows(p, n, k, circular=circular) == (hits, num)
    assert windows(Ballots((1, 2), (0,), 0, False), 1, 1) == (0, 2)


def test_adjustment_in_original_order():
    values = [Fraction(i, 100) for i in (50, 4, 1, 3, 3, 0)]
    assert holm(values) == [Fraction(i, 100) for i in (50, 12, 5, 12, 12, 0)]
    with pytest.raises(ValueError):
        holm([0.02])
    with pytest.raises(ValueError):
        run_distribution(2, 3)
    with pytest.raises(ValueError):
        windows(Ballots((1, 2), (0,)), 3, 2)
