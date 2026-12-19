import json
import math
from pathlib import Path

import numpy as np
import pytest

from kernsight.jobs import Observation, detect
from kernsight.monitor import CHANNELS, CHARTS, RANKERS, Stream, calibration, suffix_scan


def test_scan_matches_explicit_one_sided_likelihood():
    z = np.random.default_rng(43).normal(size=(24, 4))
    values = suffix_scan(z)
    for i in range(len(z)):
        for k in range(z.shape[1]):
            ratio = 0.0
            for j in range(i + 1):
                x = z[j : i + 1, k]
                mu = max(0, x.mean())
                ratio = max(ratio, (x**2 - (x - mu) ** 2).sum())
            assert np.isclose(values[i, k] ** 2, ratio)


def test_no_future_values_change_prior_charts_or_ranks():
    rng = np.random.default_rng(476)
    records = [
        Observation(tuple(a), tuple(b))
        for a, b in zip(rng.integers(10, 200, (40, 3)), rng.integers(1, 5, (40, 3)), strict=True)
    ]
    complete = Stream.from_records(records)
    for end in [17, 18, 23, 32]:
        prefix = Stream.from_records(records[:end])
        for group in CHANNELS:
            for method in CHARTS:
                np.testing.assert_array_equal(
                    prefix.chart(group, method), complete.chart(group, method)[: end - 16]
                )
        for method in RANKERS:
            assert prefix.rank(end - 1, method) == complete.rank(end - 1, method)
    with pytest.raises(ValueError):
        calibration([complete], 95)


def test_contract_reproduces_existing_detector_including_equalities():
    history = [Observation((40, 40), (2, 1))] * 16
    for a, b in [
        ((60, 40), (60, 40)),
        ((65, 40), (65, 40)),
        ((61, 35), (61, 35)),
        ((61, 25), (41, 61)),
        ((20, 140), (20, 120)),
    ]:
        records = history + [Observation(v, (2, 1)) for v in (a, b)]
        for group in CHANNELS:
            ref = detect(records, monitor_components=group == "combined")
            test = Stream.from_records(records)
            assert test.first(group, "contract", 1) == (ref.index if ref else None)
            if ref:
                for method, order in ref.order.items():
                    assert test.rank(ref.index, method) == order


def test_calibration_and_cross_product(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import calibrate_jobs as c
    import mixed_releases as m
    import monitor_study as q

    fresh = list(c.design())
    assert len(fresh) == 224
    assert not {s["seed"] for s in fresh} & {s["seed"] for s in m.schedule()}
    assert sum(x["versions"].count("base") == 2 for x in fresh) == 56
    rs = [
        Stream.from_records(
            [Observation((100, 100), (1, 1))] * 16 + [Observation((100 + i, 110), (1, 1))] * 2
        )
        for i in range(224)
    ]
    cuts = {str(level): calibration(rs, level) for level in c.LEVELS}
    assert math.isclose(
        cuts["95"]["combined"]["contract"], rs[213].chart("combined", "contract")[-1]
    )

    def execute(arm, counts, inputs):
        return tuple(count * f() for count, f in zip(counts, arm, strict=True)), []

    monkeypatch.setattr(m, "execute", execute)
    monkeypatch.setattr(m, "prepare", lambda *args: None)
    monkeypatch.setattr(m, "compare", lambda *args: True)
    functions = {k: {"base": lambda: 1000, "optimized": lambda: 100} for k in m.KEYS}
    case = next(s for s in m.schedule() if s["kind"] == "single")
    record = json.loads(json.dumps(m.episode(case, functions)))
    rows = list(q.evaluate(record, case, cuts))
    assert len(rows) == 43 and all(r["minimal"] == r["exact"] for r in rows)
    assert any(r["minimal"] for r in rows if r["level"] == "fixed")
