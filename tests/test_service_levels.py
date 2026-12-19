import importlib
import json
import random
from fractions import Fraction
from math import comb
from pathlib import Path

import pytest

from kernsight import minimal, pilot, queries
from kernsight import service_levels as sl


def test_power_floor_and_exact_equality():
    assert sl.cutoff(1, 5) == 1
    assert sl.cutoff(1, 6) == 2
    assert sl.minimum(2, 90) == 62
    assert sl.minimum(2, 95) == 120
    assert sl.minimum(1, 99) == 598
    for margin in [5, 10, 50, 80, 90, 95, 99]:
        p = Fraction(margin, 100)
        h = sl.shortest(margin)
        assert 20 * p**h <= 1 < 20 * p ** (h - 1)
        for n in [1, 2, 3, 4, 13, 14, 29, 59]:
            k = sl.cutoff(n, margin)
            tail = sum(comb(n, t) * p**t * (1 - p) ** (n - t) for t in range(k, n + 1))
            assert tail <= Fraction(1, 20)
            assert tail + comb(n, k - 1) * p ** (k - 1) * (1 - p) ** (n - k + 1) > Fraction(1, 20)
    assert sl.layout(3, 90).k == (29, 2, 2)
    assert sl.layout(3, 95).k == (59, 3, 3)
    assert not sl.layout(3, 95, balanced=True).possible
    assert not sl.layout(3, 90, balanced=True).possible


GOAL = minimal.Target((100, 100, 100), (0, 1), local=False)


def block(t, mask=3, loss=None):
    return pilot.Block(
        t,
        tuple(range(7)),
        {m: ((30, 30, 30) if m == mask else (100, 100, 100)) for m in range(7)},
        {m: m != loss for m in range(7)},
    )


def choose(m):
    return sl.nominate([block(i, m) for i in (0, 1)], GOAL, (0, 1, 2))


def test_asymmetric_schedule_and_no_reuse():
    trial = sl.Trial(choose(3))
    with pytest.raises(ValueError):
        trial.add(block(1))
    for t in range(29):
        assert trial.needed == ((0, 3, 2, 1) if t < 2 else (0, 3))
        trial.add(block(2 + t))
    answer = trial.result()
    assert answer.cost == 76 and answer.full_cost == 78 and answer.level == 2001
    with pytest.raises(ValueError):
        trial.add(block(44))
    failed = sl.Trial(choose(3))
    for t in range(2, 4):
        failed.add(block(t, 3, 1))
    assert not failed.needed and failed.result().level < 0
    assert not sl.nominate([block(1, 3, 3), block(2, 3, 3)], GOAL, (0, 1, 2)).mask


def test_dense_parity_under_arbitrary_timing():
    gen = random.Random(271)
    for q in (90, 95):
        for m in range(1, 7):
            for balanced in (True, False):
                for loss in (None, 3, 12, 29):
                    pick = choose(m)
                    trial = sl.Trial(pick, q, balanced=balanced)
                    rows = []
                    for t in range(trial.plan.n[0]):
                        row = block(t + 2, m, m if loss == t else None)
                        ns = {}
                        for j in row.order:
                            if j == m:
                                ns[j] = tuple(gen.randint(40, 79) for _ in range(3))
                            else:
                                ns[j] = tuple(gen.randint(80, 120) for _ in range(3))
                        item = pilot.Block(row.token, row.order, ns, row.valid)
                        rows.append(item)
                        if trial.needed:
                            trial.add(item.restrict(trial.needed))
                    assert trial.result().level == trial.dense(rows)
                    assert trial.result().cost <= trial.result().full_cost <= trial.plan.budget


def test_reversible_binding_and_archived_measurements(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    dt = importlib.import_module("duck_trial")

    class Dummy:
        def __init__(self, version):
            self.old = version == dt.PREVIOUS

        def execute(self, keys, mask, token, timed):
            assert timed and token >= -4
            if self.old:
                ns = (30, 30, 30)
            else:
                ns = (30 if mask & 1 else 100, 30 if mask & 2 else 100, 30)
            return ns, dt.oracle(keys, token)

    services = {v: Dummy(v) for v in dt.dr.ALL}
    s = next(x for x in dt.census() if not x["sham"])
    doc = json.loads(json.dumps(dt.episode(s, services)))
    t, rank, goal, result, shadow, edges, held = dt.parse(doc, s, True)
    assert result.retained == doc["final"] == 3
    assert result.cost == 76
    assert len(held) == 128 and len(shadow) == 61 and len(edges) == 4
    assert t == s["change"] + 1
    doc["final"] = 0
    with pytest.raises(ValueError, match="active"):
        dt.parse(doc, s)
    instance = dt.Instance(services, s)

    def fault(*args, **kwargs):
        instance.activate(2)
        raise RuntimeError("test interruption")

    monkeypatch.setattr(instance, "measure", fault)
    with pytest.raises(RuntimeError, match="interruption"):
        dt.install(instance, rank, goal, dt.tickets(s)["live"], [])
    assert instance.active == 0
    assert len(queries.TAGS) == len(dt.dr.RELEASES["reports"]) == 8


def test_boundaries_and_pure_preview():
    for name in queries.TAGS:
        for token in (2, -1, -2, -3, -4):
            assert queries.statements(name, token, False) != queries.statements(name, token, True)
            assert isinstance(queries.oracle(name, token), tuple)
    with pytest.raises(ValueError):
        queries.statements("other", 5, True)
    with pytest.raises(ValueError):
        queries.statements("bands", -5, False)
    with pytest.raises(ValueError):
        queries.statements("batch", "3", True)
    assert queries.expected("batch", 99)[0] == (104,)
    assert queries.expected("parts", 16384) == ((None,),)
    assert queries.expected("sort", 0) == ((None,),)
    assert queries.expected("keys", 100) == ((300, 15150),)
