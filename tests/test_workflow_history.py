"""Only synthetic files are interpreted; no workflow is executed."""

import csv
import gzip
import io
import tarfile
import time
from collections import Counter
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def history(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("workflow_history")


def sample(limit=None, outer="40", program="task", name="run tests"):
    text = f"""name: demo
on: push
jobs:
  build:
    timeout-minutes: {outer}
    runs-on: linux
    steps:
      - uses: example/setup@v5
      - name: {name}
        run: {program}
"""
    if limit is not None:
        text += f"        timeout-minutes: {limit}\n"
    return text.encode()


def matches(h, old, new):
    a, b = h.syntax.capture(old), h.syntax.capture(new)
    count = Counter()
    return list(h.match_files({}, a, b, count)), count


@pytest.mark.parametrize(
    "initial,final,direction",
    [(None, 12, "add"), (15, None, "remove"), (10, 11, "increase"), (4, 3, "decrease")],
)
def test_exact_change(history, initial, final, direction):
    rows, counts = matches(history, sample(initial), sample(final))
    assert counts["eligible"] == counts["nested"] == counts["strict"] == counts["byte"] == 1
    assert len(rows) == 1 and rows[0]["strict"][0][:4] == [1, direction, initial, final]
    assert rows[0]["weak"] == [[1, 1, direction, initial, final]]


def test_structural_and_literal_checks_differ(history):
    base, after = sample(), sample(10)
    rows, counts = matches(history, base, after.replace(b"on: push", b"on: pull_request"))
    assert counts["strict"] == 1 and not rows[0]["byte_equal"]
    rows, counts = matches(history, base, after.replace(b"linux", b"windows"))
    assert counts["strict"] == 0 and counts["weak"] == 1 and rows[0]["strict"] == []
    assert not matches(history, base, sample(10, program="other"))[0]
    assert not matches(history, base, sample(10, outer="50"))[1]["eligible"]
    assert not matches(history, base, sample(10, outer="'40'"))[1]["eligible"]
    assert not matches(history, base, base.replace(b"run: task", b'run: "timeout-minutes: 9"'))[0]


def test_unnamed_repeated_or_reordered_steps(history):
    setup = b"      - uses: example/setup@v5\n"
    before = sample()
    changed = sample(10)
    renamed = [
        x.replace(b"      - name: run tests\n        run:", b"      - run:")
        for x in (before, changed)
    ]
    _, c = matches(history, *renamed)
    assert c["strict"] == 1 and c["weak"] == 0
    rows, c = matches(history, before, changed.replace(setup, b"") + setup)
    assert c["strict"] == 0 and c["weak"] == 1 and rows[0]["weak"][0][:2] == [1, 0]
    repeated = [x.replace(setup, setup + b"        name: run tests\n") for x in (before, changed)]
    assert matches(history, *repeated)[1]["weak"] == 0
    conflict = [
        x.replace(b"run: task", b"run: task\n        id: " + s)
        for x, s in zip((before, changed), (b"x", b"y"), strict=True)
    ]
    assert not matches(history, *conflict)[0]


@pytest.mark.parametrize(
    "invalid",
    ["0", "-1", "40", "60", "'10'", "10.00", "\u0024{{ env.TIMEOUT }}", "null", "04", "[12]"],
)
def test_do_not_count_expressions_or_nonnested_values(history, invalid):
    before = sample()
    assert not matches(history, before, sample(invalid))[0]
    assert not matches(history, sample(invalid), sample(6))[0]


def test_multiple_changes(history):
    out = sample(3).replace(b"setup@v5\n", b"setup@v5\n        timeout-minutes: 11\n")
    rows, counts = matches(history, sample(20), out)
    assert counts["strict"] == 1
    assert [v[1] for v in rows[0]["strict"]] == ["add", "decrease"]
    assert not matches(history, sample(20), out.replace(b": 11", b": '11'"))[1]["strict"]


def test_yaml_ambiguity_and_inert_data(history):
    for raw in [
        b"",
        b"# unused",
        b"on: push\non: pull_request\njobs: {}",
        b"jobs: []",
        b"on: push\njobs: &r [*r]",
        b"on: &e push\njobs: {a: *e}",
        b"on: !custom foo",
        b"on: push\njobs: {<<: {}}",
        b"on: push\njobs: {}\n---\non: other",
        b"\xff",
        b"#" * (2**21 + 1),
    ]:
        assert history.syntax.safe_capture(raw) is None
    a = sample().replace(b"run: task", b"run: |\n          timeout-minutes: 3")
    assert not matches(history, a, a.replace(b": 3", b": 12"))[0]


def test_tiny_archive_and_recount(history, tmp_path):
    folder = tmp_path
    src = folder / "inputs.tar.gz"
    side = folder / "versions.csv.gz"
    blobs = {}
    with tarfile.open(src, "w:gz") as tar:
        for value in (None, 12, 20):
            raw = sample(value)
            blob = history.syntax.digest(raw)
            blobs[value] = blob
            m = tarfile.TarInfo("workflows/" + blob)
            m.size = len(raw)
            tar.addfile(m, io.BytesIO(raw))
    filename = ".github/workflows/ci.yml"
    with gzip.open(side, "wt", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(history.HEADER)
        for idx, x, y in [(0, None, 12), (1, 12, 20), (0, None, 12)]:
            writer.writerow(
                [
                    "pytest-dev/pytest",
                    str(idx) * 40,
                    *["omit"] * 4,
                    "1771000000",
                    "1771000000",
                    filename,
                    filename,
                    blobs[y],
                    blobs[x],
                    "M",
                    "True",
                    "True",
                    "True",
                    "uid",
                ]
            )
    now = time.monotonic()
    files, stats = history.index(src, now)
    assert len(files) == stats["keyword"] == 3
    meta, pairs, rows = history.link(side, files, now)
    assert meta["versions"] == 3
    report = history.summarize(pairs, rows)
    assert report["all"]["totals"]["duplicate"] == 1
    for k in history.STATS:
        assert report[k]["primary"]["jobs"] == 2
        assert report[k]["primary"]["repositories"] == 1
        assert report[k]["switches"]["jobs"] == 1
    assert "omit" not in repr(rows) and "task" not in repr(rows)
    with pytest.raises(ValueError, match="Duplicate"):
        history.summarize(pairs, rows + rows)
    rows[0]["strict"][0][3] = 400
    with pytest.raises(ValueError, match="Invalid"):
        history.summarize(pairs, rows)
