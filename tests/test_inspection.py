import csv
import json
from hashlib import sha256
from itertools import groupby
from pathlib import Path

import pytest

from kernsight import cli, inspection, templates

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "examples" / "range"
HISTORY = CASES / "history.csv"
BLOCKS = CASES / "blocks.csv"


def test_example_and_every_prefix(tmp_path):
    result = inspection.review(HISTORY)
    assert result["status"] == "pilot"
    assert result["alarm"]["ranking"] == ["C", "B", "A"]
    assert result["nominee"] is None
    pin = result["plan_sha256"]
    with pytest.raises(ValueError, match="changed"):
        inspection.review(HISTORY, pin=pin, local=False)
    lines = BLOCKS.read_text().splitlines(True)
    part = tmp_path / "measurements.csv"
    part.write_text(lines[0])
    for _, group in groupby(lines[1:], key=lambda line: line.split(",")[0]):
        group = list(group)
        assert sorted(result["next_arms"]) == sorted(row.split(",")[1] for row in group)
        with part.open("a") as f:
            f.writelines(group)
        result = inspection.review(HISTORY, blocks=part, pin=pin)
    assert result["status"] == "needs_checks"
    assert result["observed_executions"] == 67 < result["full_executions"] == 73
    assert result["timing_range"]["radius_basis_points"] == 1103
    assert result["confirmation"] == {"blocks": 13, "votes_per_condition": 10}
    assert result["nominee"] == "BC"
    assert not result["next_arms"] and not result["modified_software"]
    for file, expected in [("read", "review_candidate"), ("write", "behavior_loss")]:
        check = inspection.review(HISTORY, blocks=part, checks=CASES / f"{file}.csv", pin=pin)
        assert check["timing_range"] == result["timing_range"]
        assert check["status"] == expected
    with pytest.raises(ValueError, match="Only check"):
        inspection.review(HISTORY, checks=CASES / "read.csv")
    with part.open("a") as f:
        f.writelines(x.replace("16,", "17,", 1) for x in group)
    with pytest.raises(ValueError, match="next requested"):
        inspection.review(HISTORY, blocks=part)


def test_cli_read_only(capsys):
    cli.main(["range", "--history", str(HISTORY), "--blocks", str(BLOCKS)])
    res = json.loads(capsys.readouterr().out)
    assert res["nominee"] == "BC"
    assert not res["modified_software"]


def two(tmp_path, trigger=True):
    head, arm = inspection.headers(2)
    h, b = tmp_path / "h.csv", tmp_path / "b.csv"
    with h.open("w") as f:
        c = csv.writer(f)
        c.writerow(head)
        for i in range(18):
            c.writerow((i + 1, 1, 1, 900 if trigger and i > 15 else 100, 100))
    b.write_text(",".join(arm) + "\n")
    return h, b


def test_two_slots_invalid_outputs_and_stopping(tmp_path):
    history, blocks = two(tmp_path, trigger=False)
    assert inspection.review(history, d=2)["status"] == "no_alarm"
    with pytest.raises(ValueError):
        inspection.review(history, d=2, blocks=blocks)
    h, b = two(tmp_path)
    for i in range(3):
        with b.open("a") as f:
            for name in ("A", "B", "AB", "current"):
                f.write(f"{i},{name},{100 if name.startswith('A') else 900},100,1\n")
    req = inspection.review(h, d=2, blocks=b)
    assert req["next_arms"] == ["current", "A"]
    assert req["confirmation"]["blocks"] == 16
    before = b.read_text()
    b.write_text(before + "3,A,100,100,0\n3,current,900,100,1\n")
    loss = inspection.review(h, d=2, blocks=b)
    assert loss["status"] == "invalid_output"
    assert loss["timing_range"] is None
    for tail in (
        "2,current,100,100,1\n",
        "3,current,100,100,1\n3,B,100,100,1\n",
        "3,current,100,100,1\n3,A,0,100,1\n",
        "3,current,100,100,0\n3,A,100,100,1\n",
        "3,current,100,100,1\n3,A,100,100,1\n3,A,100,100,1\n",
    ):
        b.write_text(before + tail)
        with pytest.raises(ValueError):
            inspection.review(h, d=2, blocks=b)


def test_template_manifest_agreement_and_stale_refusal(tmp_path):
    assert len(templates.TEMPLATES) == 9
    for template, (name, keys) in templates.TEMPLATES.items():
        p = tmp_path / name
        p.parent.mkdir(exist_ok=True, parents=True)
        raw = b"raise RuntimeError('do not import this')\n"
        assert sha256(raw).hexdigest() not in keys
        p.write_bytes(raw)
        with pytest.raises(ValueError, match="Unrecognized"):
            templates.preview(tmp_path, template)
        assert p.read_bytes() == raw
    doc = json.loads((ROOT / "manifests/forms.json").read_text())
    assert doc["files"][templates.choiceguard.MODULE] == templates.CHOICES
    assert doc["revision"] == templates.REVISIONS["forms"]
    cases = json.loads((ROOT / "manifests/history.json").read_text())["cases"]
    for case in (cases[0], cases[-1]):
        assert templates.REVISIONS[case["issue"]] == case["after"]
