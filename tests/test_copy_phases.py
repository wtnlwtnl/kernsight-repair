"""End-to-end voter and parser checks without historical binaries."""

import hashlib

import pytest

from kernsight import serial
from scripts import copy_build as build
from scripts import copy_trial as trial


def test_lengths_are_the_upstream_order():
    assert len(trial.SIZES) == 178
    assert len(build.oracle_sizes()) == 1105
    assert set(trial.SIZES) <= set(build.oracle_sizes())
    assert tuple(trial.SIZES[:17]) == tuple(range(17))
    assert trial.SIZES[-1] == 131077
    for k in [15, 16, 17, 511, 512, 513, 1024, 1025]:
        assert k in build.oracle_sizes()


def test_records_include_all_three_clocks():
    data = trial.HEADER + b"".join(f"{i}, 1, 3, 7\n".encode() for i in trial.LENGTHS)
    values = trial.parse(data)
    dt = trial.timing(values, hashlib.sha256(data).hexdigest())
    assert dt[0][0] == 170
    assert dt[1][0] == 510 and dt[2][0] == 1190
    assert dt[1][2] == sum(x >= 512 for x in trial.LENGTHS) * 3 and sum(dt[1]) == 5340
    for bad in [
        data.split(b"\n", 1)[1],
        data[:-10],
        data.replace(b"0, ", b"1, ", 1),
        data.replace(b", 3,", b", -3,", 1),
        data + b"0, 1, 3, 7\n",
    ]:
        with pytest.raises(ValueError):
            trial.parse(bad)
    for bad in [values[3:], [False, *values[1:]], [99, *values[1:]]]:
        with pytest.raises(ValueError):
            trial.timing(bad, hashlib.sha256(data).hexdigest())


def example(monkeypatch, *, quiet=False, single=False, wrong=False, failure=None, badbit=False):
    guards = dict.fromkeys(trial.ALL, True)
    guards[1] = not wrong
    active = {0: (300, 100, 180), 1: (100, 100, 180), 4: (230, 100, 100), 5: (100, 100, 100)}
    if single:
        active.update({1: (100, 100, 100)})
    measurements = []

    def infer(record, arm):
        assert record["arm"] == arm
        if record["fail"]:
            return None
        x = active[5 if quiet else arm]
        return x, x, x

    monkeypatch.setattr(trial, "trial_input", infer)

    def get(key, randomize):
        bit = (key[2] % 2) if randomize else None
        if badbit and randomize:
            bit = True
        arms = key[3][::-1] if bit else key[3]
        measurements.append(key)
        return {
            "spec": key,
            "bit": bit,
            "started": 9,
            "items": [
                {"arm": a, "fail": failure == key[1] and i == 0, "process": {"ns": 700}}
                for i, a in enumerate(arms)
            ],
        }

    return trial.episode("debug/stock", 8, guards, get)


@pytest.mark.parametrize("single", [False, True])
def test_pipeline(single, monkeypatch):
    case = example(monkeypatch, single=single)
    assert case.failure is None
    assert case.alarm == 16 and case.rank == (0, 2)
    assert len(case.calls) == 16 + 48 + 12 + 52 + 160
    assert len(case.confirmation) == (26 if single else 13)
    assert case.plan.rule.default == (1 if single else 5)
    assert case.plan.rule.lookup(0) == 1
    assert case.plan.rule.lookup(4) == (1 if single else 4)
    assert (
        serial.confirm(case.plan, case.alarm, case.confirmation, case.guards, case.choices).level
        == 2
    )
    for f, b in zip(*case.held, strict=True):
        assert f.order[0] == 0 and f.order == b.order[::-1]
    assert len(case.held[0]) == len(case.held[1]) == 20


def test_no_assessment_leakage_or_silent_replacement(monkeypatch):
    case = example(monkeypatch, quiet=True)
    assert len(case.calls) == 236 and case.alarm is None
    assert not case.plan and not case.confirmation and len(case.held[0]) == 20
    veto = example(monkeypatch, wrong=True)
    assert veto.plan is None
    invalid = example(monkeypatch, failure="monitor")
    assert invalid.failure[0] == "monitor" and len(invalid.calls) == 18
    later = example(monkeypatch, failure="assess")
    assert later.failure[0] == "assess" and later.alarm == 16 and len(later.confirmation) == 13
    with pytest.raises(ValueError, match="randomization"):
        example(monkeypatch, badbit=True)


def test_unchanged_data_and_order():
    assert list(trial.schedule()) == [
        ("debug/stock", 8),
        ("opt/checked", 10),
        ("debug/checked", 6),
        ("opt/stock", 4),
    ]
    assert build.commands("opt")["stock"].count("-O2") == 1
    assert "-O2" not in build.commands("debug")["checked"]
    with pytest.raises(ValueError):
        build.checked_driver("not a matching driver")


@pytest.mark.parametrize("single", [False, True])
def test_verify_complete_and_minimal_orders(single, monkeypatch):
    from scripts import copy_study

    result = copy_study.analyze(example(monkeypatch, single=single))
    assert result["alarms"]["serial"] == {"t": 16, "status": "timely", "delay": 8}
    assert result["methods"]["boundary"]["supported"]
    assert result["methods"]["fixed"]["supported"] == single
    assert result["decision_calls"] == 64 and result["serial_calls"] == 48
    if not single:
        assert not result["methods"]["switch"]["issued"]
        assert result["extremes"] == {"0": [1, 4], "1": [1], "4": [4], "5": [5]}
        assert all(r["by_arm"]["SL"]["elapsed_job"] == 0 for r in result["clock"]["orders"])


def test_no_later_rescue(monkeypatch):
    from scripts import copy_study

    assert copy_study.analyze(example(monkeypatch, quiet=True))["methods"] == {}
    invalid = copy_study.analyze(example(monkeypatch, failure="confirm"))
    assert "clock" not in invalid and not invalid["methods"]["boundary"]["issued"]
    refused = copy_study.analyze(example(monkeypatch, failure="assess"))
    assert refused["methods"]["boundary"]["issued"]
    assert not refused["methods"]["boundary"]["supported"]
    assert "methods" not in copy_study.analyze(example(monkeypatch, failure="monitor"))
