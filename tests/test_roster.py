import json
from pathlib import Path

import pytest

from kernsight import cli
from kernsight.deadline_review import review

DATA = Path(__file__).resolve().parents[1] / "examples" / "deadlines"
HISTORY, BLOCKS, CHECKS = (DATA / name for name in ("history.csv", "blocks.csv", "checks.csv"))


def inputs(tmp_path):
    roster = tmp_path / "requests.csv"
    roster.write_text("request\n" + "".join(f"{n}\n" for n in range(4, 37)))
    blocks = tmp_path / "prefix.csv"
    blocks.write_text("\n".join(BLOCKS.read_text().splitlines()[:22]) + "\n")
    return {"roster": roster, "blocks": blocks, "draw": tmp_path / "plan.json"}


def test_create_reuse_and_complete(tmp_path):
    args = inputs(tmp_path)
    report = review(HISTORY, **args)
    assert report["status"] == "confirm"
    assert report["frozen_pilot"]["votes_per_condition"] == 12
    record = report["finite_roster"]
    assert record["remaining"] == 20 and record["columns"] == 4
    assert report["next_request"] == record["requests"][0]
    original = args["draw"].read_bytes()
    assert review(HISTORY, **args) == report
    assert len(set(record["requests"])) == 13
    # Duplicate the trial values under fresh IDs to exercise the importer only.
    values = BLOCKS.read_text().splitlines()[22:]
    for i, token in enumerate(record["requests"]):
        with args["blocks"].open("a") as f:
            for line in values[4 * i : 4 * i + 4]:
                f.write(f"{token}," + line.split(",", 1)[1] + "\n")
        next_report = review(HISTORY, **args)
        if i < 12:
            assert next_report["next_request"] == record["requests"][i + 1]
    assert next_report["status"] == "needs_checks"
    # At the higher cutoff the original example now supports the anchor only.
    assert next_report["check_arms"] == ["AC"]
    with pytest.raises(ValueError, match="unrequested action"):
        review(HISTORY, **args, checks=CHECKS)
    checks = tmp_path / "pair.csv"
    checks.write_text(
        "\n".join(
            line
            for line in CHECKS.read_text().splitlines()
            if line.startswith("check,") or ",AC," in line
        )
        + "\n"
    )
    assert review(HISTORY, **args, checks=checks, protect="none")["status"] == "outside_report"
    decision = review(HISTORY, **args, checks=checks, protect="all")
    assert decision["status"] == "review_candidate"
    assert decision["review_candidate"] == "AC"
    assert decision["observed_executions"] == 73
    assert decision["finite_roster"] == record
    assert original == args["draw"].read_bytes()


def test_refuse_new_draw_after_seeing_measurements_or_checks(tmp_path):
    args = inputs(tmp_path)
    with pytest.raises(ValueError, match="completed"):
        review(HISTORY, **args, checks=CHECKS)
    assert not args["draw"].exists()
    args["blocks"] = BLOCKS
    with pytest.raises(ValueError, match="before supplying"):
        review(HISTORY, **args)
    assert not args["draw"].exists()


def test_commitment_and_order_checked(tmp_path):
    args = inputs(tmp_path)
    d = review(HISTORY, **args)["finite_roster"]
    src = args["blocks"].read_text()
    other = d["requests"][1]
    wrong = [f"{other}," + line.split(",", 1)[1] for line in BLOCKS.read_text().splitlines()[22:26]]
    args["blocks"].write_text(src + "\n".join(wrong) + "\n")
    with pytest.raises(ValueError, match="in order"):
        review(HISTORY, **args)
    args["blocks"].write_text(src.replace("15764818", "15764817"))
    with pytest.raises(ValueError, match="Draw does not match"):
        review(HISTORY, **args)
    args["blocks"].write_text(src)
    old = args["roster"].read_text()
    args["roster"].write_text(old + "500\n")
    with pytest.raises(ValueError, match="Draw does not match"):
        review(HISTORY, **args)
    args["roster"].write_text(old)
    for chosen in [list(reversed(d["requests"])), [True] * 13, [4] * 13, None]:
        args["draw"].write_text(json.dumps({**d, "requests": chosen}))
        with pytest.raises(ValueError, match="Draw does not match"):
            review(HISTORY, **args)


def test_constraint_and_roster_validation(tmp_path):
    args = inputs(tmp_path)
    roster = args["roster"]
    with pytest.raises(ValueError):
        review(HISTORY, roster=roster)
    with pytest.raises(ValueError):
        review(HISTORY, roster=roster, draw=args["draw"])
    old = roster.read_text()
    for text in [old + "3\n", old + "5\n", "request\n4\n", "request,a\n4,5\n"]:
        roster.write_text(text)
        with pytest.raises(ValueError):
            review(HISTORY, **args)
    assert not args["draw"].exists()
    roster.write_text("request\n" + "".join(f"{n}\n" for n in range(4, 18)))
    assert review(HISTORY, **args)["status"] == "insufficient_roster"
    assert not args["draw"].exists()


def test_cli_draw(tmp_path, capsys):
    a = inputs(tmp_path)
    cli.main(
        [
            "deadlines",
            "--history",
            str(HISTORY),
            "--roster",
            str(a["roster"]),
            "--blocks",
            str(a["blocks"]),
            "--draw",
            str(a["draw"]),
        ]
    )
    assert json.loads(capsys.readouterr().out) == review(HISTORY, **a)


def test_full_budget_draw_is_distinct_and_cannot_be_reinterpreted(tmp_path):
    args = inputs(tmp_path)
    report = review(HISTORY, **args, full_budget=True)
    draw = report["finite_roster"]
    assert (draw["sample_size"], draw["remaining"], draw["votes_per_condition"]) == (14, 19, 12)
    with pytest.raises(ValueError, match="Draw does not match"):
        review(HISTORY, **args)
    with pytest.raises(ValueError, match="fixed roster only"):
        review(HISTORY, full_budget=True)
    # Repeat one valid response for this parser test, under distinct IDs.
    # No claim that these rows model a live queue.
    raw = BLOCKS.read_text().splitlines()[22:26]
    with args["blocks"].open("a") as f:
        for token in draw["requests"]:
            for line in raw:
                f.write(f"{token}," + line.split(",", 1)[1] + "\n")
    done = review(HISTORY, **args, full_budget=True)
    assert done["observed_executions"] == 77
    assert done["status"] in ("needs_checks", "insufficient")
