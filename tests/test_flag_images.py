import copy
from collections import Counter
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("flag_images")


class Engine:
    def __init__(self, constant=False):
        self.constant = constant

    def block(self, ops, linked, ticket, order, binding, timed):
        times = []
        for mask in order:
            if not timed:
                values = [0, 0, 0]
            elif ticket >= 1000:
                values = [5] * 3
            elif binding == 3 or self.constant:
                values = [100] * 3
            else:
                values = [100 if mask & 1 else 900, 100 if mask & 2 else 220, 100]
            times.append(values)
        return [ticket, list(order), times, [[0] * 3 for _ in order]]


def make(trial, constant=False):
    spec = next(s for s in trial.schedule() if s["installed"] == 4)
    # Keep eight consecutive full requests after onset, for the paired controls.
    spec = dict(spec, small=[*spec["small"][:12], 44, 45, 46, 47])
    doc = trial.record(spec, Engine(constant))
    return trial.replay(spec, doc), doc


def test_allocation_and_timing(trial):
    all_specs = trial.schedule()
    assert Counter(s["group"] for s in all_specs) == {
        "mixed": 120,
        "reversed": 20,
        "forward": 20,
        "sham": 20,
    }
    for s in all_specs:
        assert s["m"] == (24 if s["group"] == "sham" else 12)
        for start in range(0, 48, 12):
            assert sum(start <= i < start + 12 for i in s["small"]) == 4
    assert trial.band("band19", 14) == 19
    assert trial.band("clock_late", 14) == 24
    assert trial.band("unpriced", 14) == 14
    assert trial.band("joint", 3) == 8
    assert trial.band("filtered", None) is None


def test_same_alarm_different_confirmation(trial):
    item, doc = make(trial)
    assert len(doc["permutation"]) == 36
    assert len(doc["bits"]) == 13
    assert len(item.actions) == 1
    assert item.signals["joint"] == item.signals["band19"] == 14
    assert item.signals["minimax"] == 16
    assert item.signals["filtered"] == 20
    assert item.signals["binary"] == 20
    assert item.signals["simple"] == 14
    study = import_module("flag_images_study")
    row = study.summary(item, doc)
    stats = study.group([row])
    assert stats["calls"]["confirm"] == 52
    for label in trial.RULES:
        assert stats["procedures"][label]["tests"]["bsds"]["both"] == 1
    assert row["procedures"]["band19"]["band"] == 19
    assert row["procedures"]["unpriced"]["band"] == 14
    assert row["procedures"]["band19"]["k"] > row["procedures"]["unpriced"]["k"]
    assert stats["procedures"]["simple"]["monitor"] == 30
    assert stats["procedures"]["band19"]["monitor"] == 54
    assert stats["procedures"]["band19"]["membership"]["all_in_top_two"] == 1
    assert stats["band19_minus"]["minimax"]["panels"]["bsds"] == {"gain": 0, "loss": 0}


def test_early_not_made_timely_by_pricing(trial):
    def spike(ops, linked, ticket, order, binding, timed):
        spike.calls += 1
        t = 100 if spike.calls <= 19 + 24 else 900
        return [ticket, list(order), [[t if timed else 0] * 3], [[0] * 3]]

    spike.calls = 0
    from types import SimpleNamespace

    spec = next(s for s in trial.schedule() if s["installed"] == 4)
    # Use a known allocation so early stops are deterministic even on replay.
    ask = trial.p.Traffic(spec, engine=SimpleNamespace(block=spike))
    bits = trial.src.Choices()
    item, perm = trial.run(spec, ask.ask, bits, list(range(36)))
    assert not item.rankings and not item.plans and not item.actions
    doc = {"bits": bits.values, "entries": ask.entries, "permutation": perm}
    study = import_module("flag_images_study")
    row = study.summary(item, doc)
    for name in trial.RULES:
        rec = row["procedures"][name]
        assert rec["early"] and not rec["timely"] and not rec["issued"]
        assert rec["band"] is None and rec["wasted_pilot"] == 21


def test_silence_and_allocation_guards(trial):
    item, doc = make(trial, True)
    assert not any(item.signals.values()) and not doc["bits"]
    for mutator in (
        lambda d: d["permutation"].append(36),
        lambda d: d["permutation"].__setitem__(0, d["permutation"][1]),
        lambda d: d["bits"].append(0),
        lambda d: d["entries"].pop(),
    ):
        clone = copy.deepcopy(doc)
        mutator(clone)
        with pytest.raises(ValueError):
            trial.replay(item.spec, clone)
    sham = next(s for s in trial.schedule() if s["group"] == "sham")
    d = trial.record(sham, Engine(True))
    assert len(d["permutation"]) == 48
    assert not trial.replay(sham, d).actions


def test_hard_and_later_inputs_cannot_change_proposal(trial):
    item, doc = make(trial)
    doc["bits"][-1] ^= 1
    with pytest.raises(ValueError):
        trial.replay(item.spec, doc)
    doc["bits"][-1] ^= 1
    for phase, entry in doc["entries"]:
        if phase in ("bsds", "large"):
            for arm, times in zip(entry[1], entry[2], strict=True):
                if arm:
                    times[:] = [9999] * 3
    other = trial.replay(item.spec, doc)
    assert other.plans == item.plans
    study = import_module("flag_images_study")
    stats = study.group([study.summary(other, doc)])["procedures"]["joint"]
    assert stats["issued"] == 1 and not stats["tests"]["bsds"]["both"]
