from pathlib import Path

import numpy as np
import pandas as pd


def test_exclude_crossings_before_observable_time_and_equal_boundary(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import clock_study as c

    n = 5
    meta = pd.DataFrame(
        {"type": 1, "offset": [240, 240, 239, 240, 60], "start": 0, "end": [480] * 4 + [120]}
    )
    pred = len(c.CLOCK)
    m = len(c.VIEWS)
    paths = np.zeros((n, m, pred - 1))
    for i, t in enumerate((240, 250, 240, 230, 240)):
        paths[i, :, np.flatnonzero(c.CLOCK[1:] == t)[0] :] = 1
    part = {"paths": paths, "credit": np.ones((n, m, pred)), "reference": np.zeros((30, m))}
    c.check(part, 30, n)
    x = c.measure(meta, np.zeros(n, dtype=int), part)
    t = x.loc[x.method == "D"]
    assert t.index.size == n
    assert t.strict.tolist() == [0, 1, 1, 0, 0]
    assert t.complete.tolist() == [0, 1, 0, 0, 0]
    assert t.at_zero.tolist() == [True, False, False, False, False]
    assert t.issued.tolist() == [True, True, True, True, False]
    later = c.measure(meta, np.ones(n, dtype=int), part)
    assert later.loc[later.method == "D", "strict"].tolist() == [1, 1, 1, 0, 0]


def test_training_clock_positive_only_after_onset(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import clock_study as c

    cases = [
        c.st.Case(c.CLOCK[:, None, None], None, np.array([True]), 1, 240 - d * 10) for d in range(5)
    ]
    for i, item in enumerate(cases):
        X, y = c.design(cases, [i])
        assert np.array_equal(X[y, 0], np.arange(item.onset + 10, item.onset + 121, 10))
        assert all(X[~y, 0] <= item.onset)
    shift = c.shifts(1422, "shift")
    assert set(shift) == set(range(5))
    assert np.array_equal(shift, c.shifts(1422, "shift"))
    assert not c.shifts(1422, "strict").any()
