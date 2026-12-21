"""Separate pass on the unflagged member of the original task, always in position 5."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from runner import HERE, run_one, setup

from comparator import selected
from records import check


def main(lab, output, fixed, events, record):
    check(output != fixed, "use separate paths for the two settings")
    hashes = setup(lab)
    check(hashes == json.loads((HERE / "inputs.json").read_bytes()), "input versions")
    cases = sorted(selected(), key=lambda r: (-int(r["budget"]), int(r["event"])))
    failed = []
    for r in cases:
        if events and r["event"] not in events:
            continue
        try:
            for folder in (output, fixed):
                for k in "pwab":
                    check((folder / f"{r['event']}-{k}.json").is_file(), "run original tasks first")
            run_one(lab, output, r, "c", 5, hashes, record, fixed)
        except Exception as error:
            print("failure", r["event"], type(error).__name__, str(error)[:2400], flush=True)
            failed.append(r["event"])
    check(not failed, f"missing comparisons {failed}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--controlled", type=Path, required=True)
    p.add_argument("--only", nargs="+")
    p.add_argument("--record", action="store_true")
    a = p.parse_args()
    main(a.lab.resolve(), a.output.resolve(), a.controlled.resolve(), a.only, a.record)
