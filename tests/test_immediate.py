"""Verify information, time and applicable confirmation strength separately."""

import random
from fractions import Fraction
from pathlib import Path

import pytest

from kernsight import immediate, neutral, priority, serial
from scripts import immediate_proof, immediate_study


def test_next_band_and_rank_inputs():
    for t in [14, 15, 22, 23]:
        # A final run of 7 after an idle is one short of an ordinary alarm.
        h = "." * (t - 9) + "+." + "+" * 7
        n = immediate_study.stop(immediate.Watch, h)
        assert n.distance == 1 and n.position == t
        assert n.schedule == t + (t % 2) and n.evidence == (t - 1, t)
        other = immediate_study.stop(neutral.Watch, h + "++")
        assert other.position == t + 1 and other.binary
        h = "." * (t - 9) + "++." + "+" * 6
        n = immediate_study.stop(immediate.Watch, h)
        assert n.distance == 2 and n.schedule == neutral.DEFER[t]
    w = immediate.Watch()
    for _ in range(8):
        w.add(1)
    assert w.alarm.binary and w.alarm.evidence == (7, 8)
    with pytest.raises(ValueError):
        w.add(0)
    for d in (True, -1, 8, None):
        with pytest.raises(ValueError):
            immediate.requirement(15, d)


def test_no_lookahead_or_invented_observations():
    rng = random.Random(907263)
    for _ in range(1600):
        s = "".join(rng.choices("-+.", weights=[1, 6, 2], k=24))
        new = immediate_study.stop(immediate.Watch, s)
        old = immediate_study.stop(neutral.Watch, s)
        if not new:
            assert not old
            continue
        assert old and old.crossing == new.position
        assert new.position <= new.schedule <= old.position <= new.position + 2
        assert immediate_study.stop(immediate.Watch, s[: new.position]) == new
        for key in (serial, priority):
            assert key.price(new.schedule) >= key.price(old.position)
        observed = s[: new.position] + "+" * 8
        # A possible future is used here in the independent test, not in the monitor.
        binary = next(
            t
            for t in range(8, len(observed) + 1)
            if observed[t - 8 : t] == "+" * 8 or (t >= 11 and observed[t - 11 : t].count("+") >= 10)
        )
        assert binary - new.position == new.distance


def test_earlier_notification_can_be_a_loss():
    row = {"signs": ".....++." + "+" * 6 + "..", "m": 15, "times": {"revised": 16, "immediate": 14}}
    out = immediate_study.comparison(row)
    assert out["schedule"] == 16
    assert immediate_study.summarize([out])["events"] == {"timely/early": 1}
    row["signs"] = row["signs"][:14]
    row["times"]["revised"] = None
    out = immediate_study.comparison(row)
    assert immediate_study.summarize([out])["events"] == {"censored/early": 1}


def test_upper_set_by_coordinates():
    data = immediate_proof.experiment()
    raw = (Path(__file__).resolve().parents[1] / "results/immediate/literal.txt").read_bytes()
    immediate_proof.check(data, raw)
    assert len(data["schedules"]) == 7
    assert all(
        (d["maximum"] > Fraction(1, 20)) == key.startswith("raise-")
        for key, d in data["schedules"].items()
    )
    with pytest.raises(ValueError):
        immediate_proof.check(data, raw.replace(b"53876069761024", b"53876069760000", 1))
