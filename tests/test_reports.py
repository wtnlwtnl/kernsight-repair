"""No third-party application code is imported in this replay."""

import json
import shutil
import sys
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def series(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("replay_reports")


def test_exact_recording_and_reader_pair_only(series, monkeypatch):
    mapping = json.loads((series.ROOT / "manifests/reports-replay.json").read_text())
    assert series.source_version() == mapping["reader"]
    assert series.compatible(mapping["recorded"])
    assert series.compatible(mapping["reader"])
    assert not series.compatible("a" * 64)
    monkeypatch.setattr(series, "source_version", lambda: "b" * 64)
    assert not series.compatible(mapping["recorded"])
    assert not series.compatible(mapping["reader"])


def test_miss_list_round_trip_and_unmodified_counts(series, monkeypatch, tmp_path):
    folder = tmp_path / "reports"
    shutil.copytree(series.ROOT / "results/reports", folder)
    monkeypatch.setattr(sys, "argv", ["replay_reports.py", "--out", str(folder), "--verify"])
    series.main()
    result = folder / "reports.json"
    doc = json.loads(result.read_text())
    i = next(q for q in doc["units"] if q["name"] == "paths")
    misses = i["intervention"]["evidence"]["audit"]["previous"]["misses"]
    assert misses == [0, 10]
    misses[0] += 1
    result.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="Reported regression replay differs"):
        series.main()
