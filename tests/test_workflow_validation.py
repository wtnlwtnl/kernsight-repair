import hashlib
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("workflow_validation")


def test_secondary_link_encoding(check):
    repo, token = check.key(
        {"repo": "p", "commit": "c", "file": "f", "old": "o", "blob": "n", "job": "j"}
    )
    assert repo == "p"
    assert token == hashlib.sha256(b"p\0c\0f\0n\0o").hexdigest() + ".j"


def test_opposing_shifts_and_equal_keys(check):
    a = {("p", "x"): 1, ("p", "y"): 3, ("p", "z"): 2}
    b = {("p", "x"): 1, ("p", "y"): 4, ("q", "w"): 2}
    r = check.compare(a, b, {"p": 3}, {"p": 2, "q": 1})
    assert r["sum_abs_difference"] == 2
    assert r["same_edit"] == r["same_id_different_edit"] == 1
    assert r["python_only"] == r["go_only"] == 1
    assert len(r["different_edits"]) == 3
    with pytest.raises(ValueError):
        check.compare(a, b, {"p": 2}, {"p": 2, "q": 1})


@pytest.mark.parametrize(
    "seq", [[], [[-1, 0, 1]], [[0, 1, 1]], [[1, 0, 361]], [[0, 2, 3], [0, 3, 1]]]
)
def test_invalid_steps(check, seq):
    key = "e" * 64 + "." + "d" * 64
    with pytest.raises(ValueError):
        check.check_rows(
            {"Edits": {"p": {key: {"Outer": 400, "Steps": seq}}}, "Eligible": {"p": 1}}
        )


def test_cross_language_pair_encoding(check, tmp_path):
    pairs = import_module("workflow_pairs")
    fp = pairs.fingerprint({"02" * 32: 400, "01" * 32: 15})
    assert fp == (2, "dc1f50d424cc546a4cda92cbdfa9678e98d0b715808aa37cf1e8697481d8ece8")
    log = tmp_path / "pairs"
    row = f"{'0' * 64} {fp[0]} {fp[1]}\n"
    log.write_text(row)
    assert pairs.read_pairs(log) == {bytes(32): fp}
    log.write_text(row * 2)
    with pytest.raises(ValueError):
        pairs.read_pairs(log)


@pytest.mark.parametrize("other", ["same", "key", "missing", "extra"])
def test_reconcile_file_links(check, other):
    import zlib

    p = import_module("workflow_pairs")
    text = b"on: push\njobs:\n  x:\n    timeout-minutes: 30\n    steps:\n    - run: echo hello\n"
    a, b = bytes(32), bytes([1]) * 32
    files = {a: zlib.compress(text), b: zlib.compress(b"- [" if other == "extra" else text + b"\n")}
    path = ".github/workflows/x.yml"
    entry = ("p", "c", "_", path, path, b.hex(), a.hex(), "M", False, "id")
    link = hashlib.sha256(f"p\0c\0{path}\0{b.hex()}\0{a.hex()}".encode()).digest()
    foreign = b"y" if other == "key" else b"x"
    d = p.fingerprint({hashlib.sha256(foreign).hexdigest(): 30})
    result = p.audit([entry, entry], files, {} if other == "missing" else {link: d})
    p.validate(
        result,
        {
            k: result["counts"].get(k, 0)
            for k in ("go_paired", "python_paired", "go_jobs", "python_jobs")
        },
    )
    if other == "same":
        assert result["counts"]["same_jobs"] == 1
        assert not result["differences"]
    else:
        assert (
            result["differences"][0]["side"]
            == {"key": "different_jobs", "missing": "python_only", "extra": "go_only"}[other]
        )
