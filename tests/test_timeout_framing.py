"""Check history linkage, lexical units and the fixed audit population."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts import timeout_framing as tf

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results" / "timeout-framing"


def test_archive_verifies():
    rows, repos = tf.corpus(ROOT / "results")
    indicators = json.loads((ARCHIVE / "indicators.json").read_text())
    records = tf.validate(repos, indicators)
    assert tf.study(ROOT / "results", ARCHIVE) == json.loads((ARCHIVE / "study.json").read_text())
    assert sum(1 for r in records.values() if r.get("missing")) == 1
    assert len(tf.contexts(records)["positive"]) == 26
    with pytest.raises(ValueError):
        tf.validate(repos, indicators[:-1])
    with pytest.raises(ValueError):
        tf.validate(repos, [indicators[1], *indicators[1:]])
    with pytest.raises(ValueError):
        tf.validate(repos, [{**indicators[0], "extra": ""}, *indicators[1:]])
    with pytest.raises(ValueError):
        tf.validate(repos, [{**indicators[0], "full": ["stall"] * 2}, *indicators[1:]])
    assert sum(len(r["strict"]) for r in rows) >= 867


def test_do_not_combine_terms_across_descriptions():
    rows = [
        {"repo": "p", "commit": "a", "strict": [[1, "add"]]},
        {"repo": "p", "commit": "b", "strict": [[1, "add"]]},
        {"repo": "q", "commit": "c", "strict": [[1, "decrease"], [2, "increase"]]},
        {"repo": "q", "commit": "c", "strict": [[1, "decrease"]]},
        {"repo": "q", "commit": "d", "strict": [[1, "add"]]},
    ]
    values = [["timeout"], ["stall"], ["timeout", "stall", "instability"]]
    labels = {k: {"full": y, "title": []} for k, y in zip("abc", values, strict=True)}
    labels["d"] = {"missing": True}
    result = tf.language(rows, labels)
    counts = result["counts"]
    assert counts["repository"]["readable"] == 2 and counts["repository"]["complete"] == 1
    assert counts["repository"]["full"]["timeout_with"]["stall"] == 1
    assert counts["repository"]["full"]["positive"] == 1
    assert counts["revision"]["full"]["positive"] == 1
    assert counts["job"]["full"]["positive"] == 2
    assert result["directions"]["mixed"]["total"] == 1
    assert result["timeout_overlap"]["101"] == 1
    assert result["timeout_overlap"]["000"] == 1


def test_review_order_and_category_consistency():
    sample = {"positive": ["a"], "negative": ["b"]}
    rows = [
        {"sha": "a", "tags": ["long_run", "stall"], "grounds": "two steps"},
        {"sha": "b", "tags": ["unclear"], "grounds": "merge only"},
    ]
    assert tf.review(rows, sample)["positive"]["explained"] == 1
    assert tf.review(rows, sample)["negative"]["explained"] == 0
    for bad in [rows[::-1], rows[:1], [rows[0], rows[0]]]:
        with pytest.raises(ValueError):
            tf.review(bad, sample)
    for bad in ([], ["other", "unclear"], ["stall", "unreadable"], ["stall", "stall"]):
        with pytest.raises(ValueError):
            tf.review([{**rows[0], "tags": bad}, rows[1]], sample)


@pytest.mark.skipif(not shutil.which("node"), reason="Node required for public message extraction")
def test_extract_scope_and_trailer_filter():
    result = subprocess.run(
        [
            "node",
            "-e",
            r"""
        const {project} = require("./scripts/timeout_message.cjs");
        const msg = "Step timed out\r\n\r\nSometimes hung after 30 min\r\n";
        const a = project(msg + "Signed-off-by: slow runtime\r\n");
        const b = project(msg.replace(/\r/g, ""));
        console.log(JSON.stringify([a,b]));
        """,
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    a, b = json.loads(result.stdout)
    assert a == b
    assert a["title"] == ["timeout", "step"]
    assert a["full"] == ["timeout", "stall", "instability", "amount", "step"]
