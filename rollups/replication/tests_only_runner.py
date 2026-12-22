"""Recollect one controlled CI comparison per selected tests-only member."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from runner import HERE, run_one, setup

from control_repeats import BASE, choose, schedule
from records import Reader, check
from transport import verified


def main(lab, output, record):
    check(output.resolve() != (BASE / "observations").resolve(), "use a separate results folder")
    output.mkdir(parents=True, exist_ok=True)
    inputs = setup(lab)
    check(inputs == json.loads((HERE / "inputs.json").read_bytes()), "workload version")
    items = choose(Reader())
    failures = []
    for job, role, pos in schedule(items):
        tag = job["event"] + "-" + role
        name = tag + ".json"
        ref = BASE / "observations" / name
        if not record:
            check(ref.is_file(), "missing published checksum")
        try:
            # No original-setting directory. Preserve the new observations
            # separately even when a CI version has already been used.
            run_one(
                lab, None, job, role, pos, inputs, record, output, archive_dir=BASE / "observations"
            )
            new = json.loads((output / name).read_bytes())
            verified(new, job, role, pos, inputs, True)
            if not record:
                old = json.loads(ref.read_bytes())
                check(old["archives"] == new["archives"], "different compiler archive")
        except Exception as ex:
            print("failure", tag, str(ex)[-1500:], flush=True)
            failures.append(tag)
    check(not failures, f"unavailable versions {failures}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument(
        "--record", action="store_true", help="make an initial collection without reference hashes"
    )
    a = p.parse_args()
    main(a.lab.resolve(), a.output.resolve(), a.record)
