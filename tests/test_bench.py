"""Constructed examples with no external datasets required."""

from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def bench(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("bench_study")


def test_keep_lusearch_final_elapsed_only(bench):
    sample = b"processed 500 in 123 msec 100 requests per second\nPASSED in 100.55 msec\n" * 105
    assert bench.data.durations(sample, "dacapo", "lusearch") == ["100.55"] * 100
    with pytest.raises(ValueError):
        bench.data.durations(sample, "dacapo", "other")
    with pytest.raises(ValueError):
        bench.data.durations(sample[:-22], "dacapo", "lusearch")


def test_integer_rounding(bench):
    assert bench.data.duration("1.0000005") == 1_000_000
    assert bench.data.duration("1.0000015") == 1_000_002
    assert bench.data.duration("1.0000015", 10**9) == 1_000_001_500
    for t in ("123msec", "1.3.0", "0", "1e3"):
        with pytest.raises(ValueError):
            bench.data.duration(t)


def test_single_channel_unmodified_and_late_spike(bench):
    times = [(100,)] * 35
    assert bench.onset(times) == (None, (150, 150))
    times[30:32] = [(130,), (130,)]
    assert bench.onset(times)[0] == 31
    square = [[(100,)] * 100, [(100,)] * 100, [(200,)] * 100, [(200,)] * 100]
    r = bench.decision(square, 3)
    assert r["alarm"] == 24 and r["mask"] == 2 and not r["cases"]
    assert r["confirm"]["every"]["level"] > 0
    assert r["assess"]["matched"]["level"] == r["assess"]["every"]["level"]


def test_wide_two_stage_obstacle_defeats_switch(bench):
    total = 30
    a = (1,) * 28 + (22, 22)
    b = (50,) * total
    square = [[(10,) * total] * 100, [b] * 100, [a] * 100, [b] * 100]
    r = bench.decision(square, 3)
    assert r["cases"] == [[(1 << 28) - 1, 1]]
    assert len(r["switch"]) == 1
    assert r["confirm"]["matched"]["switch"] == 0
    assert r["assess"]["every"]["level"] > 0
    assert r["assess"]["every"]["fixed"] == 0
    assert r["assess"]["every"]["switch"] == 0


def test_stop_before_pilot_if_early(bench):
    values = [(10,)] * 17 + [(30,)] * 83
    assert bench.decision([values] * 4, 0) == {"deployed": 0, "alarm": 18, "active": False}
    assert bench.ambiguous("laptop", "dacapo", "PH")
    assert not bench.ambiguous("laptop", "dacapo", "TG")
    assert bench.ambiguous("idle_UMA_server", "dacapo_con_scala", "TG")
    assert not bench.ambiguous("idle_NUMA_server", "dacapo_con_scala", "PH")
