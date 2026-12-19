import numpy as np
import pytest

from kernsight.continuous import Labels, alerts, evaluate, hit_credit


def test_continuous_credit_and_refraction():
    x = np.array([[0, 1], [3, 1], [1, 0], [3, 3], [0, 0], [4, 4], [0, 0], [0, 0], [0, 5]])
    assert alerts(x, 2).tolist() == [1, 5, 8]
    y = Labels(np.array([2, 5]), np.array([4, 6]), (("a",), ("b",)))
    m, rows = evaluate(np.arange(len(x)), ("a", "b"), x, y, 2)
    assert m["hits"] == 1 and m["alarms"] == 3
    assert rows[1]["right1"] == 0.5 and m["yield1"] == 0.25
    assert m["f1"] == 0.4 and rows[0]["alarm"] is None
    with pytest.raises(ValueError):
        Labels(np.array([2, 3]), np.array([4, 5]), (("a",), ("b",)))


def test_tie_probability_at_multiple_roots():
    names = ["a", "b", "c", "d", "e"]
    x = [4, 3, 3, 3, 3]
    assert hit_credit(names, x, ["c", "d"], 1) == 0.0
    assert hit_credit(names, x, ["c", "d"], 2) == 0.5
    assert np.isclose(hit_credit(names, x, ["c", "d"], 3), 5 / 6)
    assert hit_credit(names, x, ["a", "d"], 1) == 1.0
    assert hit_credit(names, x, ["missing"], 3) == 0.0
