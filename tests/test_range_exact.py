import itertools
from random import Random

from kernsight import grades, ranges
from kernsight import range_exact as exact


def test_full_law_against_all_ordered_sequences():
    rng = Random(82871)
    plan = grades.Design(6, 6)
    for n in (1, 2, 3):
        words = list(itertools.product(range(n), repeat=plan.n))
        for _ in range(80):
            width = rng.choice([1, 3, 4])
            levels = [
                tuple(rng.choice([-1, 0, 19, 991, 2001]) for _ in range(width)) for i in range(n)
            ]
            margins = [
                tuple(rng.choice((0, 1, 2, 2000, 3000, 4559, 10000)) for _ in range(width))
                for i in range(n)
            ]
            truth, wrong = exact.anchored(levels, plan)
            assert truth == ranges.level(levels, n // 2 + 1)
            supported = ranges.free(margins, n // 2 + 1)
            retained = false = length = anchor = 0
            for path in words:
                result = ranges.free([margins[i] for i in path], plan.k)
                if result:
                    retained += 1
                    false += not supported or result[0] < supported[0] or result[1] > supported[1]
                    length += result[1] - result[0] + 1
                anchor += ranges.level([levels[i] for i in path], plan.k) > truth
            assert exact.free(margins, plan) == (retained, false, length)
            assert wrong == anchor


def test_explicit_sharp_example_and_its_correction():
    values = ((2500, 500, 0), (3500, 1500, 0))
    n = 13
    assert exact.free(values, grades.Design(n, 10))[:2] == (2**n, 756)
    assert exact.free(values, grades.Design(n, 11))[:2] == (2**n, 184)
    points = [[100, 100, 100], [0, 100, 100], [100, 0, 100]]
    # Non-concurrent evidence for a common target.
    assert exact.anchored(points, grades.Design(13, 10)) == (100, 0)


def test_exact_rational_cells_match_integer_limits(monkeypatch):
    import importlib
    from fractions import Fraction
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    study = importlib.import_module("range_external")
    rng = Random(33103)
    for _ in range(1200):
        values = (rng.randint(1, 1000), rng.randint(1, 1000), rng.randint(1, 1000))
        now, old, after = values
        score = study.score(*(Fraction(v, 7).as_integer_ratio() for v in values))
        assert ranges.Geometry(1.5 * old).score((now,), (after,)) == score
