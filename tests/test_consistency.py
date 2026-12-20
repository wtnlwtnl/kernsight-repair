import itertools
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("consistency")


def test_sorted_deployments(study):
    expected = (4, 1, 4, 1, 4, 5, 4, 5)
    for perm in itertools.permutations("abc"):
        order = "".join(perm)

        def local(d, order=order):
            return sum(1 << order.index(k) for i, k in enumerate("abc") if (1 << i) & d)

        seq = [0] * 8
        for d in range(8):
            seq[local(d)] = local(expected[d])
        assert study.normalize(order, seq) == expected
        assert study.canonical(order, local(6)) == 6


def test_matching_distinguishes_coverage_and_advice(study):
    a, b = {}, {}
    original = (4, 1, 4, 1, 4, 5, 4, 5)
    opposite = (1, 1, 1, 1, 4, 5, 4, 5)
    for name, s in ((a, original), (b, opposite)):
        study.install(name, "abc", 1, 12, dict.fromkeys(study.POLICY, s))
    outcome = study.matching({"run": a, "repeat": b})["boundary"]
    assert (outcome["same"], outcome["same_size"], outcome["cells"]) == (0, 1, 6)
    with pytest.raises(ValueError):
        study.install(a, "cba", 4, 155, dict.fromkeys(study.POLICY, original))
    with pytest.raises(ValueError):
        study.normalize("abc", [0] * 8)
    with pytest.raises(ValueError):
        study.normalize("abc", [3] * 7 + [1])


def test_omissions_and_partitions(study):
    r = {}
    for keys in itertools.combinations("abcdefgh", 3):
        for direction in range(1, 7):
            study.install(
                r, keys, direction, len(r), {"fixed": (), "switch": (2,) * 8, "boundary": (2,) * 8}
            )
    s = study.influence(r, 8)
    assert all(v["n"] == 210 for v in s["omit"].values())
    assert len(s["halves"]) == 70 and all(v["fixed_gain"] == 24 for v in s["halves"])
    assert s["partitions"]["fixed"]["both_positive"] == 35
    assert s["partitions"]["switch"]["zero"] == 70
    r.popitem()
    with pytest.raises(ValueError):
        study.influence(r, 8)
