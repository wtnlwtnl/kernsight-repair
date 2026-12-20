"""Exact checks on data displayed by the paper and the figure reader."""

from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path
from zipfile import ZipFile

import pytest

from paper.redraw import CHARTS, NROWS, parse_rows, score
from paper.source_rows import capture, record

HERE = Path(__file__).resolve().parents[1] / "paper"


def test_scores():
    assert score("0/0", 4) == {"issued": 0, "supported": 0}
    assert score("--", 4) == {"issued": None, "supported": None}
    assert score("2/3", 5) == {"issued": 3, "supported": 2}
    for s in ("2/1", "2/6", "2", "", r"\midrule"):
        with pytest.raises(ValueError):
            score(s, 5)
    with pytest.raises(ValueError):
        list(parse_rows(r"Name & 1 & 2 \\", 2))


def test_source_context(tmp_path):
    record("not_saved", x=1)
    with capture(tmp_path):
        record("outer", a="∅", b=None)
        with capture(tmp_path):
            record("inner", a=1)
        record("outer", a="A", b=0)
    assert {f.name for f in tmp_path.iterdir()} == {"outer.csv", "inner.csv"}
    assert (tmp_path / "outer.csv").read_text(encoding="utf8") == "a,b\n∅,\nA,0\n"
    with pytest.raises(ValueError), capture(tmp_path):
        record("conflict", a=1)
        record("conflict", b=0)
    with pytest.raises(ValueError), capture(tmp_path):
        record("bad", x=float("inf"))
    with pytest.raises(ValueError), capture(tmp_path):
        record("../bad", x=9)


def test_release():
    with ZipFile(HERE / "figures.zip") as z, ZipFile(HERE / "editable.zip") as paper:
        manifest = dict(
            line.split("  ", 1)[::-1] for line in z.read("SHA256SUMS").decode().splitlines()
        )
        assert sorted(z.namelist()) == sorted([*manifest, "SHA256SUMS"])
        for member, digest in manifest.items():
            assert digest == hashlib.sha256(z.read(member)).hexdigest()
        for name in [k + ".pdf" for k in CHARTS] + ["policy_rows.tex", "rule_rows.tex"]:
            assert z.read("charts/" + name) == paper.read(name)
        for name, n in NROWS.items():
            assert len(z.read("charts/" + name + ".csv").decode().splitlines()) == n + 1
        for name in (HERE / "chart_inputs.txt").read_text().splitlines():
            assert z.read(name) == (HERE.parent / name).read_bytes()


def test_recheck_four_variants():
    with ZipFile(HERE / "figures.zip") as z:
        rows = list(csv.DictReader(io.StringIO(z.read("charts/f1_requests.csv").decode())))
    for name, expected in (("Current", (0, 0)), ("A", (19, 0)), ("C", (1, 0)), ("A + C", (20, 19))):
        data = [r for r in rows if r["variant"] == name]
        assert len(data) == 20
        assert tuple(sum(int(r[k]) for r in data) for k in ("job_hit", "all_hit")) == expected
        for row in data:
            job = float(row["total_ms"])
            timely = job <= float(row["job_limit_ms"]) and job * 5 < float(row["installed_ms"]) * 4
            assert timely == bool(int(row["job_hit"]))
            if int(row["all_hit"]):
                assert timely and float(row["stage_C_ms"]) <= float(row["stage_C_limit_ms"])
