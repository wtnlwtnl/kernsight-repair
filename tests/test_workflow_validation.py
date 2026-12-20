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
