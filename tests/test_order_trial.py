import copy
import json
from collections import Counter
from importlib import import_module
from pathlib import Path

import pytest

from kernsight import order_rule


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("order_trial")


class Fake:
    def __init__(self, flag=""):
        self.flag = flag

    def block(self, ops, linked, token, order, initial, timed):
        timings, diffs = [], []
        for a in order:
            if not timed:
                row = [0] * 3
            elif initial == 6 or self.flag == "constant":
                row = [100] * 3
            else:
                row = [60 if a & 1 else 230, 80 if a & 2 else 230, 50]
            timings.append(row)
            different = self.flag == "reject" or (token >= 524 and self.flag == "full")
            diffs.append([int(bool(a and different)), 0, 0])
        return [token, list(order), timings, diffs]


@pytest.fixture
def spec(trial):
    return next(s for s in trial.specifications() if s["installed"] == 1)


def test_no_hidden_bits(trial, spec, monkeypatch):
    draw = []

    def fair(n):
        assert n == 1
        draw.append(len(draw) % 2)
        return draw[-1]

    monkeypatch.setattr(order_rule.secrets, "randbits", fair)
    r = trial.record(spec, Fake())
    assert r["bits"] == draw and len(draw) == 13
    out = trial.replay(spec, json.loads(json.dumps(r)))
    assert len(draw) == 13 and out.info["mask"] == 3
    c = Counter(phase for phase, _ in r["entries"])
    assert c["bsds"] == 400 and c["window"] == c["full"] == 48
    assert c["confirm"] == 13 and c["warm"] == 3 and c["edge"] == 4
    assert sum(len(item[1]) for phase, item in r["entries"] if phase in ("pilot", "confirm")) == 73
    for name, (left, right) in out.assessment.items():
        assert {r.token for r in left} == set(trial.PANELS[name])
        for a, b in zip(left, right, strict=True):
            assert a.token == b.token and a.order[0] == 0 and a.order == b.order[::-1]


def test_reject_changes(trial, spec):
    source = trial.record(spec, Fake())
    for mutation in ("fewer", "extra", "flip", "wrong_tag", "omit", "alter"):
        d = copy.deepcopy(source)
        if mutation == "fewer":
            d["bits"].pop()
        if mutation == "extra":
            d["bits"].append(1)
        if mutation == "flip":
            d["bits"][2] ^= 1
        if mutation == "wrong_tag":
            d["entries"][-1][0] = "confirm"
        if mutation == "omit":
            d["entries"].pop()
        if mutation == "alter":
            d["entries"][-1][1][1].reverse()
        with pytest.raises(ValueError):
            trial.replay(spec, d)


@pytest.mark.parametrize("flag,active", [("constant", False), ("reject", True)])
def test_no_nomination(trial, spec, flag, active):
    d = trial.record(spec, Fake(flag))
    out = trial.replay(spec, d)
    assert not out.assessment and not out.assignments and not out.plans
    assert out.info["timely"] is active


def test_no_reroll(trial, spec, monkeypatch, tmp_path):
    monkeypatch.setattr(trial, "specifications", lambda: iter([spec]))
    (tmp_path / "000.pending").touch()
    with pytest.raises(FileExistsError):
        list(trial.journaled(tmp_path, Fake()))


def test_window_contiguous(trial):
    for w, h, a, b in ((768, 512, 481, 321), (512, 768, 321, 481)):
        raw = bytes(range(256)) * (w * h // 64)
        i, j, p = trial.window(w, h, raw)
        assert (i, j, len(p)) == (a, b, 4 * a * b)
        for x, y in ((0, 0), (2, 77), (a - 1, b - 1)):
            origin = 4 * ((y + (h - b) // 2) * w + x + (w - a) // 2)
            end = 4 * (y * a + x)
            assert p[end : end + 4] == raw[origin : origin + 4]
    with pytest.raises(ValueError):
        trial.window(768, 512, b"")


def test_diagnostic_has_no_vote(trial, spec):
    study = import_module("order_study")
    results = []
    for f in (Fake(), Fake("full")):
        doc = trial.record(spec, f)
        results.append(study.audit(trial.replay(spec, doc)))
    before, after = (r["policies"]["rule"] for r in results)
    assert all(before["issued"].values()) and before["issued"] == after["issued"]
    assert all(before["assess"][name]["both"] for name in ("bsds", "window", "full"))
    # Loosening the limits can remove necessity by making a smaller edit sufficient.
    scaled = before["assess"]["scaled"]["first"]
    assert scaled["valid"] and scaled["votes"][0] == 24 and min(scaled["votes"]) == 0
    assert not before["assess"]["scaled"]["both"]
    assert not after["assess"]["full"]["both"] and not after["assess"]["scaled"]["both"]
    assert after["assess"]["window"]["both"]
    duo = study.group(results)
    assert duo["policies"]["rule"]["average"]["full"]["both"] == 1
    assert duo["average_minus"]["sum"]["bsds"] == {"gain": [], "loss": []}
    assert len(duo["average_minus"]["fixed"]["window"]["gain"]) == 2


def test_thresholds(trial):
    study = import_module("order_study")
    assert study.thresholds(26, 1) == {
        "ordinary": 18,
        "parity": 21,
        "average": 19,
        "sum": 20,
        "opposite": 22,
    }
    assert study.thresholds(13, 4) == {
        "ordinary": 10,
        "parity": 12,
        "average": 11,
        "sum": 12,
        "opposite": 13,
    }
