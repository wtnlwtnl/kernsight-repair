"""The only expected failures belong to an earlier version of a private API."""

import gzip
import io
import json
import tarfile
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def scope(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return import_module("stream_scope")


@pytest.mark.parametrize("n", [0, 1, 10239, 10240, 10241, 81927])
def test_tar_header_and_padding(scope, n):
    payload, raw = scope.probe.fixture(n)
    assert len(raw) % 10240 == 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        assert archive.getnames() == ["file"]
        assert archive.extractfile("file").read() == payload
    checksum = int(raw[148:154], 8)
    assert checksum == sum(raw[:148]) + 32 * 8 + sum(raw[156:512])


def test_replay_checks_fixture_and_module(scope):
    path = ROOT / "results"
    inputs = json.loads((path / "language/inputs.json").read_text())
    cases = json.loads((path / "language/study.json").read_text())
    with gzip.open(path / "stream-scope/cases.json.gz") as f:
        evidence = json.load(f)
    out = scope.tally(inputs, cases, evidence)
    assert out["equal_to_upstream"] == [1, 3, 5, 7]
    assert set(map(tuple, out["calls"].values())) == {(76, 0)}
    assert len(out["partial"]) == 2
    assert all(not v["matches"] and v["matches_with_a"] for v in out["partial"].values())
    evidence["0"]["cases"][5]["format"] = "fake"
    with pytest.raises(ValueError, match="fixture"):
        scope.tally(inputs, cases, evidence)
    evidence["0"]["source"] = evidence["1"]["source"]
    with pytest.raises(ValueError, match="module"):
        scope.tally(inputs, cases, evidence)
