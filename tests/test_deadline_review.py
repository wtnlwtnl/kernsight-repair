import json
from pathlib import Path

import pytest

from kernsight import cli
from kernsight import deadline_review as review

DATA = Path(__file__).resolve().parents[1] / "examples" / "deadlines"
HISTORY, BLOCKS, CHECKS = (DATA / name for name in ("history.csv", "blocks.csv", "checks.csv"))


def review_all(**kw):
    return review.review(HISTORY, blocks=BLOCKS, checks=CHECKS, **kw)


@pytest.mark.parametrize(
    "protection,expected",
    [("all", "AC"), ("none", "A"), ("AB", "A"), ("AC", "AC"), ("C", "AC"), ("B", "A")],
)
def test_gate_and_endpoint(protection, expected):
    row = review_all(protect=protection, radius_bp=926)
    assert row["review_candidate"] == expected
    assert row["alarm"]["ranking"] == ["A", "C", "B"]
    assert row["certificate"]["decisive_stage"] == "C"
    wider = review_all(protect=protection, radius_bp=927, pin=row["plan_sha256"])
    assert wider["status"] == "outside_report"
    assert wider["review_candidate"] is None


def test_offline_cli_reproduces_published_review(capsys):
    cli.main(
        ["deadlines", "--history", str(HISTORY), "--blocks", str(BLOCKS), "--checks", str(CHECKS)]
    )
    answer = json.loads(capsys.readouterr().out)
    assert answer == json.loads((DATA / "review.json").read_text())
    assert not answer["modified_software"]
    assert len(answer["certificate"]["conditions_at_extremes"]) == 8


def test_each_prefix_names_the_next_required_bindings(tmp_path):
    raw = BLOCKS.read_text().splitlines(keepends=True)
    prefix = tmp_path / "available.csv"
    begin = review.review(HISTORY)
    assert len(begin["next_arms"]) == 7
    for group in range(1, 17):
        length = 1 + min(3, group) * 7 + max(0, group - 3) * 4
        prefix.write_text("".join(raw[:length]))
        item = review.review(HISTORY, blocks=prefix, pin=begin["plan_sha256"])
        assert not item["review_candidate"]
        if group < 3:
            assert item["status"] == "pilot"
        elif group < 16:
            assert item["status"] == "confirm"
            assert set(item["next_arms"]) == {"current", "A", "C", "AC"}
        else:
            assert item["status"] == "needs_checks" and item["check_arms"] == ["A", "AC"]
        prefix.write_text("".join(raw[: length - 1]))
        with pytest.raises(ValueError):
            review.review(HISTORY, blocks=prefix)


def test_negative_panels_revoke_branches(tmp_path):
    path = tmp_path / "guard.csv"

    def verify():
        return review.review(HISTORY, blocks=BLOCKS, checks=path)

    path.write_text(CHECKS.read_text().replace(",A,1,1", ",A,1,0", 1))
    only = verify()
    assert only["status"] == "branch_veto_anchor_only" and only["review_candidate"] == "AC"
    assert set(only["certificate"]["conditions_at_extremes"]) == {"ABC"}
    path.write_text(CHECKS.read_text().replace(",AC,1,1", ",AC,1,0", 1))
    assert verify()["status"] == "behavior_loss" and verify()["review_candidate"] is None
    for remove in (",A,1,1", "all_missing,A,1,1"):
        path.write_text("\n".join(x for x in CHECKS.read_text().splitlines() if remove not in x))
        with pytest.raises(ValueError):
            verify()


def test_unknown_gate_or_trial_fails_closed():
    for kw in ({"protect": "AAC"}, {"protect": "X"}, {"pin": "?"}, {"radius_bp": -5}):
        with pytest.raises(ValueError):
            review_all(**kw)
    with pytest.raises(ValueError):
        review.review(HISTORY, checks=CHECKS)
