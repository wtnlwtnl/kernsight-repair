"""The standalone reader checks timing and threshold changes without deployment code."""

import csv

import pytest

from scripts import crossing_check as cc


def test_every_supported_trigger(tmp_path):
    path = tmp_path / "rows.csv"
    totals = cc.run(cc.read(), csv_file=path)
    assert totals["at_500"] == 15
    with path.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1832 and sum(r["panel"] == "confirm" for r in rows) == 312
    assert (
        sum(
            int(r["jobs_bp"]) >= 500 and int(r["issued_bp"]) >= 500 and r["panel"] == "confirm"
            for r in rows
        )
        == 167
    )


def test_margin_equalities():
    t = {"times": {"0": [100, 100, 100], "1": [80, 80, 80]}}
    assert cc.tolerances(t, [100, 100, 100], 1) == [-1] * 8
    t["times"]["1"] = [150, 1, 1]
    vals = cc.tolerances(t, [100, 100, 100], 1)
    assert vals[1] == 0 and vals[0] > 0


def test_corruption_and_no_passing_bad_output():
    record = cc.read()[0]
    record["endpoint"] += 1
    with pytest.raises(ValueError, match="radius"):
        cc.analyze(record, "confirm")
    record["endpoint"] -= 1
    record["confirm"][0]["valid"]["0"] = False
    with pytest.raises(ValueError, match="Invalid"):
        cc.analyze(record, "confirm")
