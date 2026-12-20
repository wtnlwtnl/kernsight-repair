"""Synthetic public metadata only. No network or execution of workflow files."""

from datetime import datetime, timedelta, timezone
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def late(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("late_study")


def workflow(minutes=3, outer=10, cmd="noop", extra="", duplicate=False):
    step = f"""      - name: unit
        run: {cmd}
        timeout-minutes: {minutes}
"""
    return (
        f"""name: Example
on: [push]
jobs:
  task:
    timeout-minutes: {outer}
    {extra}
    steps:
"""
        + step * (1 + int(duplicate))
    ).encode()


def test_recognize_strict_and_partial(late):
    check = late.recent.inspect
    a, b = workflow(), workflow(5)
    (hit,) = check(a, b)["opportunities"]
    assert hit["strict"] and hit["same_command"] and hit["old"] == 3 and hit["new"] == 5
    (changed,) = check(a, workflow(5, cmd="different"))["opportunities"]
    assert not changed["strict"] and not changed["same_command"]
    (alt,) = check(a, workflow(5, extra="runs-on: local"))["opportunities"]
    assert alt["same_command"] and not alt["strict"]
    for c in (workflow(2), workflow(10), workflow(5, 12), workflow(5, duplicate=True)):
        assert not check(a, c)["opportunities"]


def test_select_earliest_exact_completed_first_attempt(late):
    repo, sha, path = "a/b", "a" * 40, ".github/workflows/a.yml"
    r = {"status": "completed", "head_sha": sha, "event": "push", "run_attempt": 1, "path": path}
    runs = [
        r | {"id": 1, "run_attempt": 2},
        r | {"id": 2, "status": "queued"},
        r | {"id": 3},
        r | {"id": 4},
    ]
    info = {
        "repo": repo,
        "commit": sha,
        "files": [path],
        "event": "push",
        "total": 4,
        "exact": 4,
        "date": "2026-12-15",
        "matches": runs,
    }
    frame = [[repo, sha, [path]]]
    selected, count = late.choose(frame, [info])
    assert selected[repo, sha, path] == 3 and count["path"] == 4
    for k, v in (("path", path + "2"), ("head_sha", "b" * 40), ("event", "pull_request")):
        with pytest.raises(ValueError):
            late.choose(frame, [info | {"matches": [runs[2] | {k: v}]}])


def timestamp(s):
    return (
        (datetime(2026, 11, 3, tzinfo=timezone.utc) + timedelta(seconds=s))
        .isoformat()
        .replace("+00:00", "Z")
    )


def record():
    op = {"step": "s", "literal_job_name": "j", "commit": "d" * 40, "old": 1, "new": 2, "outer": 3}
    common = {"status": "completed", "conclusion": "success"}
    step = common | {
        "name": "s",
        "number": 7,
        "started_at": timestamp(100),
        "completed_at": timestamp(162),
    }
    job = common | {
        "id": 11,
        "run_id": 90,
        "head_sha": op["commit"],
        "run_attempt": 1,
        "name": "j",
        "steps": [step],
        "started_at": timestamp(0),
        "completed_at": timestamp(178),
    }
    return op, job, step


def test_guard_band_and_failures(late):
    op, job, s = record()

    def score(j=job, t=s):
        return late.match(op, 90, {"jobs": [j | {"steps": [t]}]})

    assert score()["status"] == "witness" and score()["fits_new"]
    assert score(job | {"completed_at": timestamp(179)})["status"] == "measured"
    assert score(t=s | {"completed_at": timestamp(161)})["status"] == "measured"
    assert score(t=s | {"completed_at": timestamp(179)})["status"] == "timestamps"
    assert score(t=s | {"started_at": None})["status"] == "timestamps"
    assert score(t=s | {"conclusion": "skipped"})["status"] == "step_verdict"
    assert score(job | {"conclusion": "failure"})["status"] == "job_verdict"
    assert score(job | {"name": "j (3.12)"})["status"] == "absent_job"
    assert score(job | {"run_attempt": 2})["status"] == "wrong_identity"
    assert score(job | {"head_sha": "y"})["status"] == "wrong_identity"
    assert score(job | {"run_id": 80})["status"] == "wrong_identity"


def test_duplicate_names_or_partial_page_are_not_a_witness(late):
    op, j, s = record()
    assert late.match(op, 90, {"jobs": [j], "count": 2})["status"] == "incomplete_jobs"
    assert late.match(op, 90, {"jobs": [j] * 30})["status"] == "uncertain_jobs"
    assert late.match(op, 90, {"jobs": [j, j | {"id": 12}]})["status"] == "multiple_jobs"
    assert (
        late.match(op, 90, {"jobs": [j | {"steps": [s, s | {"number": 2}]}]})["status"]
        == "multiple_steps"
    )


def test_public_digest_projection(late):
    public = import_module("late_public")
    _, _, s = record()
    reduced = public.invocation(s | {"ignored": "private"})
    assert set(reduced) == {"name", "status", "conclusion", "started_at", "completed_at"}
    assert reduced["name"] == late.recent.syntax.name_id("s")
    for repo, suffix in [("bad/url/query", "runs"), ("a/b", "runs/2/logs"), ("a/..", "runs")]:
        with pytest.raises(ValueError):
            public.get(repo, suffix, {})
