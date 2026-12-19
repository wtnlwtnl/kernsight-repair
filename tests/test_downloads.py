import hashlib
import json
from pathlib import Path

import pytest


class Response:
    status_code = 200

    def __init__(self, data):
        self.contents = data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        return None

    def iter_content(self, _):
        yield self.contents


def fixture(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import fetch_data

    monkeypatch.setattr(fetch_data, "ROOT", tmp_path)
    (tmp_path / "manifests").mkdir()
    return fetch_data


def write(tmp_path, name, source):
    (tmp_path / "manifests" / (name + ".json")).write_text(
        json.dumps({k: hashlib.sha256(v).hexdigest() for k, v in source.items()})
    )


def test_fresh_multi_directory_download_and_verification(tmp_path, monkeypatch):
    m = fixture(tmp_path, monkeypatch)
    source = {f"rca_data/day-{i}/trace/calls.csv": str(i).encode() for i in (1, 2)}
    write(tmp_path, "nezha-traces", source)
    urls = {m.uri("nezha-traces", k): v for k, v in source.items()}
    monkeypatch.setattr(m.requests, "get", lambda url, **kw: Response(urls[url]))
    folder = tmp_path / "data"
    m.fetch("nezha-traces", folder)
    monkeypatch.setattr(m.requests, "get", lambda *a, **kw: pytest.fail("Unexpected request"))
    m.fetch("nezha-traces", folder, verify=True)
    for k, v in source.items():
        assert (folder / k).read_bytes() == v
    assert not list(folder.rglob("*.download"))
    path = folder / next(iter(source))
    path.write_bytes(b"other")
    with pytest.raises(ValueError, match="Corrupt"):
        m.fetch("nezha-traces", folder)
    assert path.read_bytes() == b"other"


def test_parts_assembled_in_suffix_order(tmp_path, monkeypatch):
    m = fixture(tmp_path, monkeypatch)
    file = m.AM_METRICS
    source = {file + ".part-0001": b"b", file + ".part-0000": b"a", "other.csv": b"h"}
    write(tmp_path, "amtrace", {**source, file: b"ab"})
    urls = {m.uri("amtrace", k): v for k, v in source.items()}
    monkeypatch.setattr(m.requests, "get", lambda url, **kw: Response(urls[url]))
    folder = tmp_path / "data"
    m.fetch("amtrace", folder)
    assert (folder / file).read_bytes() == b"ab"
    m.fetch("amtrace", folder, verify=True)


def test_reject_relative_escape_before_download(tmp_path, monkeypatch):
    m = fixture(tmp_path, monkeypatch)
    write(tmp_path, "nezha", {"../other": b"x"})
    with pytest.raises(ValueError, match="Invalid manifest"):
        m.fetch("nezha", tmp_path / "data")
