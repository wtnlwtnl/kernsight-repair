"""Check calendar release, the finite proof and physical witnesses."""

import json
import random
from fractions import Fraction
from pathlib import Path

import pytest

from kernsight import neutral, order_rule, pilot, serial, shadow
from scripts import neutral_audit, neutral_proof, neutral_study, neutral_tree

ROOT = Path(__file__).resolve().parents[1] / "results/neutral"


def trigger(sequence):
    w = neutral.Watch()
    for x in sequence:
        if w.add(x):
            return w.alarm
    return None


def test_sign_boundaries():
    ref = shadow.Reference.from_times([(4,)] * 16)
    assert neutral.sign(ref, (5,), (4,)) == 0
    assert neutral.sign(ref, (6,), (4,)) == 1
    assert neutral.sign(ref, (6,), (7,)) == -1
    assert neutral.sign(ref, (9,), (9,)) == 0
    with pytest.raises(TypeError):
        neutral.sign((4,), (2,), (2,))


def test_wait_and_precedence():
    assert trigger([1] * 8) == neutral.Signal(8, True, 8, (7, 8))
    assert trigger([1] * 7 + [0] * 6 + [1, -1, -1]) == neutral.Signal(16, False, 14, (7, 14))
    assert trigger([1] * 7 + [0] * 14 + [1, -1, 0]) == neutral.Signal(24, False, 22, (7, 22))
    assert trigger([1] * 7 + [0] * 16 + [1]) == neutral.Signal(24, False, 24, (7, 24))
    # One idle before seven positives, a binary crossing on position 15.
    assert trigger([-1] * 5 + [1, 0] + [1] * 8) == neutral.Signal(15, True, 14, (14, 15))
    assert trigger([1] * 4 + [-1] + [1] * 6) == neutral.Signal(11, True, 11, (10, 11))
    assert trigger([1, -1] * 12) is None
    w = neutral.Watch()
    for bad in [True, None, -2, 2, 1.0, "1"]:
        with pytest.raises(ValueError):
            w.add(bad)
    for _ in range(24):
        w.add(0)
    with pytest.raises(ValueError):
        w.add(1)
    w = neutral.Watch()
    for _ in range(8):
        w.add(1)
    with pytest.raises(ValueError):
        w.add(-1)


def test_literal_and_reduced_match_real_monitor():
    rng = random.Random(8217161)
    for _ in range(2400):
        seq = rng.choices((-1, 0, 1), weights=(1, 1, 6), k=24)
        s = neutral_proof.START
        t, observed = None, None
        yes = []
        for j, x in enumerate(seq, 1):
            if s[0] is not None and x == 1:
                yes.append(j)
            s = neutral_proof.next_state(s, x)
            if s is None or s[0] is None and j not in neutral.DEFER:
                t = j
                observed = (j - 1, j) if s is None else tuple(yes[-2:])
                break
        outcome = trigger(seq)
        assert (t, observed) == ((outcome.position, outcome.evidence) if outcome else (None, None))
        assert t == neutral_study.alarm(seq)["revised"]


def test_censoring():
    ref = shadow.Reference.from_times([(2,)] * 16)
    short = neutral_study.compare(1, "test", 5, ref, [((3,), (2,))] * 7)
    assert neutral_study.classify(short, "binary") == "censored"
    assert neutral_study.classify(short, "binary", True) == "silent"
    assert neutral_study.classify({"unavailable": True}, "binary") == "missing"
    assert neutral_study.summarize([short])["methods"]["binary"]["calls"] == 0


def test_witness_through_actual_confirmation():
    data = bytes.fromhex((ROOT / "tree.hex").read_text())
    record = json.loads((ROOT / "witness.json").read_bytes())
    assert neutral_tree.prefix() == record["prefix"]
    assert neutral_tree.replay(data) == record["counts"] == {"false_average": 392, "rejected": 7800}
    plan = neutral_tree.plan()
    flags = dict.fromkeys(plan.arms, True)
    votes = neutral_tree.realize()
    assignments = [order_rule.Orientation(plan.arms, b) for b in (0, 1)]
    errors = 0
    for end in range(8192):
        i = 1
        seen = []
        other = []
        for j in reversed(range(13)):
            bit = (end >> j) & 1
            m = data[i - 1]
            seen.append((bit, (m >> (bit * 4)) & 15))
            other.append(votes[(m >> ((1 - bit) * 4)) & 15])
            i = 2 * i + bit
        attained = [sum(column) for column in zip(*(votes[m] for _, m in seen), strict=True)]
        if min(attained) < 11:
            continue
        choices = [assignments[b] for b, _ in seen]
        rows = [
            pilot.Block(t + 3, c.order, neutral_tree.timing(m), flags)
            for t, (c, (_, m)) in enumerate(zip(choices, seen, strict=True))
        ]
        report = serial.confirm(plan, 15, rows, flags, choices)
        assert report.minimum == min(attained) and report.level > 0
        assert any(
            a + sum(t) <= 13 for a, t in zip(attained, zip(*other, strict=True), strict=True)
        )
        errors += 1
    assert errors == 392
    assert Fraction(1, 256) + Fraction(247 * errors, 256 * 8192) > Fraction(1, 20)


def test_independent_integer_check():
    data = (ROOT / "literal.txt").read_bytes()
    report = neutral_audit.compare(ROOT, data)
    assert report["charges"] == 325
    with pytest.raises(ValueError):
        neutral_audit.compare(ROOT, data.replace(b"392", b"391", 1))
    with pytest.raises(ValueError):
        neutral_audit.compare(ROOT, data.replace(b"53876069761024", b"53876069761025", 1))
