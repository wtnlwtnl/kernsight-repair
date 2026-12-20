"""Verify physical pairing, both clocks and error on a restarted suite."""

import gzip
import json

import pytest

from scripts import ctest_study as c


def launches(fail=None):
    items = []
    header = {"key": "power", "identity": [["a", "b"], "CTest", "b", "b"]}
    for t in range(29):
        bit = (t - 16) % 2 if t >= 16 else None
        order = ["new"] if bit is None else (["new", "old"] if bit else ["old", "new"])
        items.append(
            {
                "block": t if bit is None else t - 16,
                "bit": bit,
                "order": order,
                "phase": "reference" if bit is None else "pair",
            }
        )
        for side in order:
            items.append(
                {
                    "side": side,
                    "key": "power",
                    "ok": True,
                    "code": 0,
                    "roster": ["b", "a"],
                    "method": "CTest",
                    "host": "b",
                    "label": "b",
                    "wall_ns": 220_000_000,
                    "suite_ns": 220_000_000 if side == "old" else 210_000_000,
                    "test_ns": 45_000_000 if side == "old" else 20_000_000,
                    "output_sha256": "a" * 64,
                }
            )
            if (t, side) == fail:
                items[-1].update(ok=False, code="timeout", failure="stop")
                return header, items
    return header, items


def test_clock_and_assignment():
    head, rows = launches()
    meta, base, pairs = c.read_trial(iter(rows), head)
    assert meta["invocations"] == 42 and meta["time_ns"] == 42 * 220_000_000
    stats = c.scores(base, pairs)
    for k, n in (("old_first", 7), ("new_first", 6), ("overall", 13)):
        r = stats[k]
        assert r["n"] == r["masked"] == r["without_saving"] == n
        assert r["robust_without_saving"] == n and r["optimized_masked"] == 0
        assert r["median_ns"]["new"] == [210_000_000, 20_000_000]
    assert json.loads(json.dumps(stats)) == stats
    invalid = rows.copy()
    invalid[32] = dict(invalid[32], bit=1)
    with pytest.raises(ValueError):
        c.read_trial(iter(invalid), head)
    for bad in (rows[1:], rows[:-1], rows + rows[-1:]):
        with pytest.raises(ValueError):
            c.read_trial(iter(bad), head)


def test_nonuniform_clocks():
    ref = c.twice_reference([(100, 50)] * 8 + [(110, 51)] * 8)
    assert ref == [210, 101]
    a = c.outcome(ref, (150, 76), (120, 33))
    assert a["masked"] and a["without_saving"]
    assert not c.outcome(ref, (150, 76), (119, 33))["without_saving"]
    assert not c.outcome(ref, (150, 76), (120, 33), 1)["masked"]
    assert not c.outcome(ref, (158, 76), (128, 33))["masked"]
    assert c.outcome((200, 100), (150, 75), (120, 33)) == {
        "fits": True,
        "slow": False,
        "masked": False,
        "without_saving": False,
    }


def test_incomplete_means_stop():
    head, rows = launches((19, "old"))
    meta, _, pairs = c.read_trial(iter(rows), head)
    assert meta["incomplete"] == {"phase": "pair", "side": "old", "block": 3, "reason": "stop"}
    assert len(pairs) == 3
    with pytest.raises(ValueError):
        c.read_trial(iter(rows + rows[-1:]), head)
    head, rows = launches()
    rows[-2]["roster"].append("new-test")
    with pytest.raises(ValueError):
        c.read_trial(iter(rows), head)


def test_controller_writes_an_assignment_before_the_two_runs(tmp_path):
    header, rows = launches()
    feed = iter(rows)
    bits = iter([x["bit"] for x in rows if x.get("phase") == "pair"])
    path = tmp_path / "paired.jsonl"

    def server(side):
        entry = next(feed)
        if "bit" in entry:
            assert json.loads(path.read_bytes().splitlines()[-1]) == entry
            entry = next(feed)
        assert entry["side"] == side
        return entry

    with path.open("w") as stream:
        assert c.trial.conduct(header, stream, server, lambda: next(bits))
    assert [json.loads(line) for line in path.read_bytes().splitlines()] == [header, *rows]


def test_paused_cases_still_count_and_cannot_hide_trials(monkeypatch, tmp_path):
    _, steps = launches()
    ready = {
        v["side"]: {"record": v, "build": {"commands": {"flags": ["debug"]}}}
        for v in steps
        if "side" in v
    }
    monkeypatch.setattr(c, "inventory", lambda _: (ready, {}))
    result = c.study(tmp_path, ["power"], ["power"])
    assert result["overall"]["selected"] == result["overall"]["preflight_only"] == 1
    assert result["overall"]["calls"] == result["overall"]["complete"] == 0
    assert "report" not in result["cases"]["power"]
    with pytest.raises(ValueError, match="duplicate"):
        c.study(tmp_path, ["power"], ["power", "power"])
    with pytest.raises(ValueError, match="successful preflights"):
        c.paused_case({"new": ready["new"]}, "power")
    ready["old"]["record"]["roster"].append("added")
    with pytest.raises(ValueError, match="Different preflight"):
        c.paused_case(ready, "power")
    path = tmp_path / "power.jsonl.gz"
    header, rows = launches()
    path.write_bytes(
        gzip.compress(
            b"".join(json.dumps(row).encode() + b"\n" for row in [header, *rows]), mtime=0
        )
    )
    with pytest.raises(ValueError, match="started comparison"):
        c.study(tmp_path, ["power"], ["power"])
    monkeypatch.setattr(c, "verify_header", lambda *_: None)
    assert c.study(tmp_path, ["power"])["overall"]["complete"] == 1
    (tmp_path / "power.jsonl").touch()
    with pytest.raises(ValueError, match="Duplicate CTest trial"):
        c.study(tmp_path, ["power"])
