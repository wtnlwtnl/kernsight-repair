from fractions import Fraction
from itertools import combinations, product

import pytest

from kernsight import deadlines, necessity, serial
from scripts import serial_proof


def detect(bits):
    watch = serial.Watch()
    for t, value in enumerate(bits, 1):
        if watch.add(bool(value)):
            return t
    return None


def test_gaps_and_delay():
    for start in range(17):
        assert detect([0] * start + [1] * 8) == start + 8
    for start in range(14):
        for gap in range(11):
            t = detect([0] * start + [j != gap for j in range(11)])
            assert start + 8 <= t <= start + 11
    assert detect([1] * 5 + [0] + [1] * 5) == 11
    assert detect([1] * 4 + [0] + [1] * 5 + [0] + [1] * 4) is None
    for bad in (0, 1, "0", None):
        with pytest.raises(ValueError):
            serial.Watch().add(bad)
    for tape in ([False] * 24, [True] * 8):
        w = serial.Watch()
        for v in tape:
            w.add(v)
        with pytest.raises(ValueError):
            w.add(True)


def test_forward_against_direct():
    for t in (8, 11, 12, 13):
        paths = product((0, 1), repeat=t)
        count = sum(detect(p) is not None for p in paths)
        assert serial_proof.probability(serial.WINDOWS, t) == Fraction(count, 1 << t)
    encoded = {t: serial.price(t) for t in range(8, 25)}
    bound = serial_proof.fees(serial_proof.burden(), encoded)
    assert max(bound) == Fraction(104019, 2097152) < Fraction(1, 20)
    assert bound[-1] == max(bound)
    for m in (0, 8, 11, 16, 20, 24):
        assert serial_proof.bellman(m, encoded) == bound[m]


def test_design_moves():
    for t in (8, 15, 16, 18, 19, 23, 24):
        d = serial.design(t, 1)
        assert d.average == 19 and d.opposite == 22 + int(t > 18) + int(t > 23)
        assert serial.design(t, 3).average == 11 + int(t > 18)
        assert serial.design(t, 4).average == 11 + int(t > 15)
        assert serial.design(t, 8).average == 12
        assert serial.design(t, 16).average == 12 + int(t > 18)
        assert serial.design(t, 17).average == 13
    for t, b in ((7, 1), (25, 4), (8, True), (8, 2), (8, -3), (9.0, 1)):
        with pytest.raises(ValueError):
            serial.design(t, b)


def test_constant_size_formula():
    for w in (2, 3, 4, 5):
        assert serial.size(deadlines.Rule(w, 1)) == 1
        assert serial.size(deadlines.Rule(w, 3)) == 3
        for m in range((1 << w) - 1):
            p = deadlines.Rule(w, 3, ((m, 1),))
            assert serial.size(p) == 2 + 2 * (w - m.bit_count())
        for i, j in combinations(range((1 << w) - 1), 2):
            if i & j in (i, j):
                continue
            assert not serial.size(deadlines.Rule(w, 3, ((i, 1), (j, 1))))
            cases = ((i, 1), (j, 2))
            p = deadlines.Rule(w, 3, cases)
            assert serial.size(p) == 3 + 2 * len(necessity.Policy(w, 3, cases).forces())
    width = 2048
    a, b = (1 << 1024) - 1, ((1 << 2048) - 1) ^ (1 << 1023)
    p = deadlines.Rule(width, 3, ((a, 1), (b, 2)))
    assert serial.size(p) == 3 + 2 * 1024
