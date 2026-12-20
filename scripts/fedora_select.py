"""Select high-change packages and duration neighbours from the public Fedora table."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path

SOURCE = "https://github.com/pytest-dev/pytest/issues/9478#issuecomment-1006625473"
SHA = "3d4e83231dfada008f373dda3f472590cc4b188f4dfdb83a093dc0e9a05c61c6"
BASE = Path(__file__).resolve().parents[1] / "results/fedora"


def read(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError("Changed public measurements")
    with path.open(newline="") as f:
        lines = list(csv.DictReader(f, delimiter="\t"))
    previous = None
    for row in lines:
        old = Decimal(row["old_s"])
        new = Decimal(row["new_s"])
        pct = Decimal(row["change_pct"])
        if (
            old <= 0
            or new <= 0
            or new - old != Decimal(row["change_s"])
            or abs(100 * (new - old) / old - pct) > Decimal("0.0050001")
            or previous is not None
            and previous > pct
        ):
            raise ValueError(f"Inconsistent row {row['package']}")
        previous = pct
    if len(lines) != 933 or len({r["package"] for r in lines}) != 933:
        raise ValueError("Incomplete or duplicated comparison")
    return lines


def select(lines):
    changes = [r for r in lines if Decimal(r["change_pct"]) > 100]
    available = {
        r["package"]: r
        for r in lines
        if r["package"].startswith("python-") and abs(Decimal(r["change_pct"])) <= 5
    }
    if len(changes) != 16 or len(available) != 285:
        raise ValueError("Unexpected selection frame")
    pairs = []
    for primary in changes:
        target = Decimal(primary["old_s"])
        chosen = min(available, key=lambda k: (abs(Decimal(available[k]["old_s"]) - target), k))
        pairs.append({"high": primary, "near": available.pop(chosen)})
    return pairs


def report(path):
    rows = read(path / "timings.tsv")
    return {
        "source": SOURCE,
        "source_table": SHA,
        "packages": len(rows),
        "doubled": sum(Decimal(r["change_pct"]) == 100 for r in rows),
        "pairs": select(rows),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=BASE)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    outcome = report(args.out)
    path = args.out / "selection.json"
    if args.verify:
        if outcome != json.loads(path.read_text()):
            raise ValueError("Selection differs")
    else:
        with path.open("x") as f:
            json.dump(outcome, f, indent=2)
            f.write("\n")
    print(outcome["packages"], outcome["doubled"], len(outcome["pairs"]))


if __name__ == "__main__":
    main()
