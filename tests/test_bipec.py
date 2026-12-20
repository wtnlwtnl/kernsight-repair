"""No external detector dependency needed to check the stream adapter."""

import csv
from importlib import import_module
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("bipec_study")


def test_first_arrival_not_backdated(module):
    readings = np.ones((53, 2))
    readings[16:, 1] = 1.04
    readings[24:, 1] = 1.45
    readings[33:, 0] = 1.4
    points = [[40, 0, [33]], [31, 1, [16, 24]], [23, 1, [16]], [19, 0, [14]]]
    times, cases = module.first(readings, points)
    assert times == {"bipec": 23, "bipec5": 31, "total": 40, "total5": 40}
    assert cases["bipec"][:3] == [23, 1, 16]
    assert cases["bipec5"][:3] == [31, 1, 24]
    assert module.first(readings, list(reversed(points))) == (times, cases)
    readings[41:, :] = 100000
    assert module.first(readings, points) == (times, cases)


def test_decline_and_start_of_shift_before_warmup(module):
    arr = np.ones((26, 1))
    arr[10:] = 2
    arr[18:] = 0.5
    times, points = module.first(arr, [[16, 0, [10]], [25, 0, [10, 18]]])
    assert not points and not any(times.values())


def test_no_future_readings_or_hidden_errors(module):
    child = import_module("bipec_child")
    seen = []

    class Probe:
        def main(self, f, name, plot):
            assert name == "ratio" and not plot
            seen.append([float(r["ratio"]) for r in csv.DictReader(f)])
            if len(seen[-1]) == 21:
                raise RuntimeError("captured once for each channel")
            return [16] if len(seen[-1]) == 19 else []

    arr = np.ones((29, 2))
    arr[:, 1] = np.arange(29) + 1
    positions = [16, 18, 20]
    result = child.singles(Probe(), arr.tolist(), positions)
    assert result["errors"] == [[20, 0, "RuntimeError"], [20, 1, "RuntimeError"]]
    assert result["constant"] == 3 and result["calls"] == 6
    assert seen[-1] == list(range(1, 22)) and seen[0] == [1] * 17
    assert result["points"] == [[18, 0, [16]], [18, 1, [16]]]
    module.trial.validate(arr, positions, result)
    for overrides in [
        {"points": [[18, 0, [19]]]},
        {"points": [[18, 0, [16, 16]]]},
        {"points": [[20, 0, [17]]]},
        {"constant": 0},
        {"ns": 0},
        {"calls": 7},
    ]:
        with pytest.raises(ValueError):
            module.trial.validate(arr, positions, result | overrides)
