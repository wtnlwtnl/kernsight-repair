"""Confirm the raw pairing, ordering, endpoints and exact finite probabilities."""

import importlib
from decimal import Decimal
from pathlib import Path

import pytest


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("ttmde_study")


def raw(series):
    return {
        "primaryMetric": {"scoreUnit": "ops/s", "rawData": [series[:] for _ in range(5)]},
        "measurementTime": "1000 ms",
        "forks": 5,
        "benchmark": "example",
        "params": {"size": "N"},
    }


def test_strict_and_rotated_vote(study):
    a = raw([10] * 100)
    b = raw([8] * 100)
    b["primaryMetric"]["rawData"][3][76] = Decimal("7.999999999999999999999999")
    b["primaryMetric"]["rawData"][0][7] = 7
    d = {"votes": study.data.votes(a, b)}
    assert sum(map(sum, study.unpack(d, "all20"))) == 2
    assert study.unpack(d, "last20")[3][26] == 1
    assert study.unpack(d, "rotated20")[3][1] == 1
    assert sum(map(sum, study.unpack(d, "rotated20"))) == 1
    assert sum(map(sum, study.unpack(d, "last5"))) == 250


def test_bad_inputs(study):
    a = raw([10] * 100)
    for b in (
        raw([None] * 100),
        raw([-1] * 100),
        raw([0] * 100),
        raw([7] * 99),
        raw([Decimal("NaN")] * 100),
        {**a, "params": {"size": "M"}},
        {**a, "measurementTime": "200 ms"},
    ):
        with pytest.raises(ValueError):
            study.data.votes(a, b)
    with pytest.raises(ValueError):
        study.unpack({"votes": {"rotated20": ["f" * 13] * 5}}, "rotated20")


def test_circular_sampling_extremes(study):
    models = {str(b): study.design(26, b) for b in study.LENGTHS}
    roster = (tuple([0] * 25 + [1] * 25),) * 5
    results = study.schedule(roster, models)
    assert results["yes"] == 125
    whole = results["returns"]["26"]
    assert whole["ordinary"] == 5 * 16
    assert whole["chunk"] == 0
    from math import comb

    singles = results["returns"]["1"]
    assert singles["ordinary"] == 125**26 * sum(comb(26, k) for k in range(18, 27))
    assert singles["ordinary"] == singles["chunk"]


def test_annotation_keys_must_be_unique(study):
    row = "x_HWO_b,rxjava::a::a_param_1,True,REGRESSION\n"
    fields = "mutant,bench,mde_detected,mde_verdict\n"
    parsed = study.data.annotations((fields + row).encode())
    assert next(iter(parsed.values()))["published"]
    with pytest.raises(ValueError):
        study.data.annotations((fields + row + row).encode())
