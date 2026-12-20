from fractions import Fraction
from itertools import combinations_with_replacement, product
from math import comb

import pytest

from kernsight import flag_runs as runs


def scan(d, interrupted, bits):
    for t in range(d, len(bits) + 1):
        if all(bits[t - d : t]):
            return t
        if interrupted and t >= d + 3 and sum(bits[t - d - 3 : t]) >= d + 2:
            return t
    return None


@pytest.mark.parametrize("interrupted", [False, True])
def test_watch_and_worst_continuation(interrupted):
    for d in range(1, 9):
        p = runs.Policy((d,), 8, interrupted)
        for word in product((False, True), repeat=8):
            watch = runs.Watch([], p)
            for i, bit in enumerate(word):
                delay = scan(d, interrupted, word[:i] + (True,) * d) - i
                assert runs._remaining(watch.state, d, interrupted) == delay
                if watch.add(bit):
                    break
            assert watch.alarm == scan(d, interrupted, word)
            with pytest.raises(ValueError):
                watch.add(True)


def brute_bounds(p, prices):
    result = {}
    for h in range(1 + p.horizon):
        for head in product((False, True), repeat=p.size + h):
            d = p.delays[sum(head[: p.size])]
            pay = []
            for tail in product((False, True), repeat=p.horizon - h):
                t = scan(d, p.interrupted, head[p.size :] + tail)
                pay.append(0 if t is None else 1 if t <= h else prices[t - 1])
            k = sum(head)
            key = h, k
            result[key] = result.get(key, 0) + Fraction(max(pay), comb(p.size + h, k))
    return result


@pytest.mark.parametrize("interrupted", [False, True])
def test_exact_bounds_and_optima(interrupted):
    prices = tuple(Fraction(i, 36) for i in (3, 3, 2, 2, 1))
    size = 2
    tables = {}
    for v in combinations_with_replacement(range(1, 7), size + 1):
        p = runs.Policy(v, 5, interrupted)
        table = runs.envelope(p, prices)
        assert table == brute_bounds(p, prices)
        tables[v] = max(table.values())
    for alpha in map(Fraction, (0, "1/20", "1/6", "2/5", 1)):
        valid = [v for v, cost in tables.items() if cost <= alpha]
        assert runs.calibrate(size, prices, interrupted, alpha).delays == min(valid)
        optimum = tuple(map(min, zip(*valid)))
        loss, solution = min((max(x - y for x, y in zip(v, optimum)), v) for v in valid)
        plan, lo, L = runs.minimax(size, prices, interrupted, alpha)
        assert (plan.delays, lo, L) == (solution, optimum, loss)


def test_full_calendar_and_greedy_cost():
    prices = runs.schedule()
    assert prices[0] == prices[14] > prices[15] > prices[-1]
    greedy = runs.calibrate(24, prices)
    assert greedy.delays[:3] == (2, 3, 15)
    bad = runs.Policy((2, 3, 14) + (25,) * 22, 24)
    assert runs.envelope(bad, prices)[9, 2] > Fraction(1, 20)
    plan, minima, loss = runs.minimax(24, prices)
    assert plan.delays[:3] == (4, 4, 5) and loss == 2
    assert max(x - y for x, y in zip(greedy.delays, minima)) == 12
    for p in (plan, greedy):
        assert max(runs.envelope(p, prices).values()) <= Fraction(1, 20)
    alone = runs.calibrate(24, runs.schedule("alarm"))
    assert max(runs.envelope(alone, prices).values()) > Fraction(1, 20)
    assert runs.schedule("late") == (prices[-1],) * 24


@pytest.mark.parametrize("h", range(7))
def test_whole_roster_orders(h):
    p = runs.Policy((2, 3, 7), 6)
    expected = [0] * 7
    for reference in product((0, 1), repeat=8):
        if sum(reference) != 4:
            continue
        d = p.delays[sum(reference[:2])]
        for changed in product((0, 1), repeat=7):
            if sum(changed) == 5:
                bits = reference[2 : 2 + h] + changed[: 6 - h]
                expected[scan(d, True, bits) or 0] += 1
    assert runs.stop_counts(p, (8, 4), (7, 5), h) == tuple(expected)


def test_refuse_wrong_streams_and_prices():
    p = runs.Policy((1, 2), 1)
    for vals in ([1], [0], [False, False], []):
        with pytest.raises(ValueError):
            runs.Watch(vals, p)
    with pytest.raises(ValueError):
        runs.Watch([False], p).add(0)
    for v in ((), (0.1,), (Fraction(0), Fraction(1, 5)), (Fraction(2),)):
        with pytest.raises(ValueError):
            runs.calibrate(1, v)
    for args in [((1, 1), (1, 0), 1), ((1, 1), (1, 2), 0), ((1, 0), (0, 0), 0)]:
        with pytest.raises(ValueError):
            runs.stop_counts(p, *args)
    for spec in [([], 24), ((26,), 24), ((1,), 0), ((1.0,), 24)]:
        with pytest.raises(ValueError):
            runs.Policy(*spec)


def test_minimax_lower_bound():
    prices = runs.schedule()
    _, lo, _ = runs.minimax(24, prices)
    one = runs.Policy(tuple(min(25, d + 1) for d in lo), 24)
    charges = runs.envelope(one, prices)
    assert charges[8, 9] == max(charges.values()) == Fraction(4034919335987, 78430129356800)
    assert charges[8, 9] > Fraction(1, 20)


def test_reference_count_and_separated_phases():
    from scripts import flag_study

    # All flags in the second roster, no healthy flags anywhere.
    policy = runs.Policy((1, 2, 3), 24)
    for h in (0, 6, 12, 18, 24):
        stops = runs.stop_counts(policy, (27, 0), (50, 50), h)
        metrics = flag_study.score(stops, h)
        assert metrics["timely"] == metrics["eight"] == int(h < 24)
        assert metrics["monitored"] == min(h + 1, 24)
        assert metrics["early"] == 0
    # One extra reference flag delays by one, without changing the suffix.
    w = runs.Watch([True, False], policy)
    assert w.add(True) is None
    assert w.add(True) == 2
    with pytest.raises(ValueError):
        flag_study.collect(b"unexpected")


def test_f1_and_first_iteration_are_distinct():
    import json
    from pathlib import Path

    from scripts import flag_study

    raw = json.loads((Path(__file__).parents[1] / "results/flag-runs/input.json").read_text())
    summary = flag_study.check_counts(raw)
    assert summary["f1"] == "2089/2410"
    healthy = summary["totals"]["healthy"]
    assert [healthy[k] for k in ("first", "last", "flags", "rows")] == [65, 70, 206, 2513]
    raw["programs"]["curl"]["healthy"]["first"] = 200
    with pytest.raises(ValueError):
        flag_study.check_counts(raw)
