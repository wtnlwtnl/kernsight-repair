"""Small synthetic projections with known limits and explicit failure modes."""

import copy
import importlib
import io
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest


@pytest.fixture
def panel(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("ghrun_panel")


def stamp(m, s):
    return f"2026-02-02T00:{m:02}:{s:02}Z"


def example(panel):
    started = stamp(0, 0)
    run = {
        "id": 10,
        "check_suite_id": 20,
        "repository": "sample/sample",
        "head_sha": "a" * 40,
        "path": ".github/workflows/test.yml",
        "status": "completed",
        "event": "push",
        "run_attempt": 1,
        "conclusion": "failure",
        "run_started_at": started,
    }
    job = {
        "id": 50,
        "check_suite_id": 20,
        "name_hash": panel.name_id("tests"),
        "started_at": started,
        "completed_at": stamp(9, 58),
        "status": "completed",
        "conclusion": "success",
    }
    step = {
        "job_id": 50,
        "step_number": 3,
        "name_hash": panel.name_id("do"),
        "started_at": started,
        "completed_at": stamp(5, 2),
        "status": "completed",
        "conclusion": "success",
    }
    target = {
        "repo": run["repository"],
        "file": run["path"],
        "commit": run["head_sha"],
        "literal_job_name": job["name_hash"],
        "step": step["name_hash"],
        "type": "strict",
        "kind": "increase",
        "old": 5,
        "new": 7,
        "outer": 10,
    }
    requests = {
        k: {"groups": [], "footer": {"first": 2, "end": 5, "sha256": "a" * 64}}
        for k in ("runs", "jobs", "steps")
    }
    return [target], {"runs": [run], "jobs": [job], "steps": [step], "requests": requests}


@pytest.mark.parametrize("upper", [False, True])
def test_only_job_and_step_success_required(panel, upper):
    targets, data = example(panel)
    if upper:
        for part in ("jobs", "steps"):
            data[part][0].update(status="COMPLETED", conclusion="SUCCESS")
    summary, edited = panel.analyze(targets, data)
    assert edited[0]["last"] == "witness"
    assert edited[0]["records"] == [
        {
            "run_id": 10,
            "job_id": 50,
            "number": 3,
            "job_s": 598,
            "step_s": 302,
            "inside_s": 2,
            "beyond_s": 2,
            "witness": True,
        }
    ]
    assert set(summary["samples"]["strict"]["relaxed"]["funnel"].values()) == {1}
    assert set(summary["samples"]["weak"]["all"]["funnel"].values()) == {0}


@pytest.mark.parametrize(
    "group,changes,last",
    [
        ("runs", {"event": "pull_request"}, "revision"),
        ("runs", {"run_attempt": 2}, "revision"),
        ("runs", {"check_suite_id": None}, "push"),
        ("jobs", {"name_hash": ""}, "suite"),
        ("steps", {"name_hash": ""}, "unique_job"),
        ("jobs", {"conclusion": "failure"}, "unique_step"),
        ("jobs", {"conclusion": "FAILURE"}, "unique_step"),
        ("steps", {"conclusion": "SKIPPED"}, "unique_step"),
        ("steps", {"conclusion": None}, "unique_step"),
        ("steps", {"status": "waiting"}, "unique_step"),
        ("steps", {"started_at": stamp(7, 0)}, "unique_step"),
        ("jobs", {"started_at": stamp(0, 1)}, "unique_step"),
        ("steps", {"completed_at": stamp(9, 59)}, "unique_step"),
        ("steps", {"started_at": None}, "unique_step"),
        ("steps", {"completed_at": stamp(5, 1)}, "timed"),
        ("jobs", {"completed_at": stamp(9, 59)}, "timed"),
    ],
)
def test_rejections(panel, group, changes, last):
    t, data = example(panel)
    data[group][0].update(changes)
    (r,) = panel.classify(t, data)
    assert r["last"] == last


def test_multiple_attempts_names_and_missing_records(panel):
    t, data = example(panel)
    data["runs"].append(dict(data["runs"][0], id=11))
    assert panel.unique_suites(data["runs"]) == set()
    assert panel.classify(t, data)[0]["last"] == "push"
    data["runs"].pop()
    data["jobs"].append(dict(data["jobs"][0], id=51))
    assert not panel.chosen_jobs(t, data["runs"], data["jobs"])
    data["jobs"].pop()
    data["steps"].append(dict(data["steps"][0], step_number=4))
    assert panel.classify(t, data)[0]["last"] == "unique_job"
    data["steps"].pop()
    t.append(dict(t[0], literal_job_name="", commit="b" * 40))
    t.append(dict(t[0], kind="add", old=None))
    summary, edits = panel.analyze(t, data)
    assert [e["last"] for e in edits] == ["witness", "edited", "timed"]
    assert summary["samples"]["strict"]["all"]["funnel"]["edited"] == 3
    assert summary["samples"]["strict"]["relaxed"]["funnel"]["edited"] == 2


def test_every_timing_once_and_projection_validation(panel):
    t, data = example(panel)
    data["runs"].append(dict(data["runs"][0], id=11, check_suite_id=21))
    data["jobs"].append(dict(data["jobs"][0], id=51, check_suite_id=21))
    data["steps"].append(dict(data["steps"][0], job_id=51))
    result = panel.analyze(t, data)[0]["samples"]["strict"]["relaxed"]
    assert (result["funnel"]["witness"], result["witness_timings"]) == (1, 2)
    for k in ("runs", "jobs", "steps"):
        dup = copy.deepcopy(data)
        dup[k].append(data[k][0])
        with pytest.raises(ValueError, match="Duplicate"):
            panel.analyze(t, dup)
    data["steps"][0]["job_id"] = 4
    with pytest.raises(ValueError, match="Unrelated"):
        panel.analyze(t, data)


def test_partial_parquet(panel, monkeypatch, tmp_path):
    r = panel.ranges
    table = pa.table(
        {
            "id": [1, 2, 3, 4],
            "check_suite_id": [10, 20, 30, 40],
            "name": ["a", "b", "c", "d"],
            "status": ["completed"] * 4,
            "conclusion": ["success"] * 4,
            "started_at": [stamp(0, 0)] * 4,
            "completed_at": [stamp(4, 0)] * 4,
        }
    )
    file = io.BytesIO()
    pq.write_table(table, file, row_group_size=2)
    raw = file.getvalue()
    seen = []

    def get(label, a, b):
        assert label == "jobs"
        seen.append((a, b))
        return raw[a:b]

    monkeypatch.setitem(r.SIZES, "jobs", len(raw))
    monkeypatch.setattr(r, "fetch", get)
    a, b = panel.fetch_children(tmp_path, "jobs", {10, 35})
    assert len(seen) == 5  # footer size, metadata, one ID per group, complete first group only
    assert [len(g["ranges"]) for g in a["groups"]] == [2, 1]
    assert len(b) == 1 and b[0]["name_hash"] == panel.name_id("a") and "name" not in b[0]
    assert panel.fetch_children(tmp_path, "jobs", {10, 35}) == (a, b) and len(seen) == 5
    with pytest.raises(ValueError, match="Mixed"):
        panel.fetch_children(tmp_path, "jobs", {10})
    m, _ = r.footer("jobs", tmp_path)
    with pytest.raises(ValueError, match="Wrong column"):
        r.decode(m, 0, ["name"], len(raw), 0, raw)


def test_both_timestamps_and_full_sha(panel):
    t, data = example(panel)
    base = data["runs"][0]
    src = panel.source
    table = pa.Table.from_pylist(
        [
            dict(base, run_started_at=panel.ranges.BEGIN),
            dict(base, run_started_at=panel.ranges.END),
            dict(base, path="other"),
            dict(base, repository="other"),
            dict(base, head_sha=base["head_sha"][:-1]),
        ]
    )
    keys = {t[0]["commit"]: {(t[0]["repo"], t[0]["file"])}}
    rows = src.run_projection(table, pa.array(list(keys)), keys)
    assert rows == [[table.to_pylist()[0][c] for c in src.RUN_COLS]]
    with panel.ranges.Span(100, 30, b"sample") as span:
        assert span.seek(30) == 30 and span.read(6) == b"sample"
        with pytest.raises(ValueError, match="missing"):
            span.read(1)


def test_headroom_join_and_incomplete_coverage(panel):
    study = importlib.import_module("headroom_study")
    source = importlib.import_module("headroom_sources")
    _, data = example(panel)
    (run,) = data.pop("runs")
    run.pop("conclusion")
    blob = "d" * 64
    txt = b"on: push\njobs:\n  tests:\n    timeout-minutes: 10\n    steps:\n      - name: do\n        timeout-minutes: 5\n        run: echo x\n      - name: more\n        timeout-minutes: 4\n        run: echo y\n"
    sources = {bytes.fromhex(blob): ("nested", source.descriptors(txt))}
    totals, cohort = source.combine([run], {panel.run_view(run): {blob}}, sources)
    selection = {
        "funnel": totals,
        "cohort": cohort,
        "runs": {"footer": data["requests"].pop("runs")["footer"], "ranges": []},
    }
    data["source"] = panel.source.signature(selection)
    out = study.study(selection, data)
    assert out["complete"]["observed"] == 0
    assert out["any"]["step_over"] == 1
    data["steps"][0].update(completed_at=stamp(4, 0), status="COMPLETED", conclusion="SUCCESS")
    data["jobs"][0].update(completed_at=stamp(5, 0))
    data["steps"].append(
        {
            **data["steps"][0],
            "step_number": 4,
            "name_hash": panel.name_id("more"),
            "started_at": stamp(4, 0),
        }
    )
    out = study.study(selection, data)
    assert out["complete"]["observed"] == 1
    assert out["complete"]["step_over"] == 0
    assert out["complete"]["counts"]["high_step_low_job"]["jobs"] == 1
    assert out["complete"]["counts"]["extra_50_margin_2"]["jobs"] == 1
    assert out["complete"]["counts"]["extra_20_margin_0"]["jobs"] == 0
    assert out["complete"] == out["any"]
    data["steps"].append({**data["steps"][0], "step_number": 5})
    out = study.study(selection, data)
    assert out["complete"]["observed"] == 0 and out["any"]["eligible"] == 1
    cohort[0]["jobs"][0]["nested"][0][2] = 999
    with pytest.raises(ValueError):
        study.study(selection, data)


def test_headroom_name_collisions(panel):
    source = importlib.import_module("headroom_sources")
    yaml = b"""on: push
jobs:
  build:
    timeout-minutes: 30
    steps:
    - {name: same, timeout-minutes: 10, run: echo foo}
    - {name: same, run: echo bar}
    - {name: check, timeout-minutes: 30, run: echo baz}
  other:
    name: build
    steps:
    - {name: do, run: echo hello}
"""
    (job,) = source.descriptors(yaml)
    assert job["literal_job_name"] == ""
    assert job["nested"] == [[0, "", 10]]
    assert source.descriptors(yaml.replace(b": 30", b": 361")) == []
    assert source.descriptors(b"- [") is None


@pytest.mark.parametrize(
    "t,b,v,m,level,margin,ok",
    [
        (200, 600, 200, 300, 50, 0, False),
        (200, 600, 200, 299, 50, 0, True),
        (200, 600, 200, 299, 50, 2, False),
        (200, 302, 200, 298, 50, 2, True),
        (200, 301, 200, 298, 50, 2, False),
        (200, 300, 200, 299, 50, 0, True),
        (200, 299, 200, 299, 50, 0, False),
        (0, 900, 0, 420, 100, 0, False),
    ],
)
def test_headroom_strict_step_inclusive_job(panel, t, b, v, m, level, margin, ok):
    study = importlib.import_module("headroom_study")
    assert study.passes(t, b, v, m, level, margin) == ok


def test_headroom_weights(panel):
    study = importlib.import_module("headroom_study")
    rows = [
        {"repo": name, "flags": {"f": hit}}
        for name, hit in [("r", True), ("r", True), ("r", False), ("q", False)]
    ]
    assert study.rate(rows, "f") == {
        "jobs": 2,
        "repositories": 1,
        "equal_repo": 1 / 3,
        "max_one_repo": 2,
    }
