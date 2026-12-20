"""Check dynamic lookups, including retargeting a directory below the root."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import live_trial as trial
import refresh_study as previous

EXTRA = {
    "distinct": True,
    "left": 1,
    "right": 2,
    "relative": 2,
    "traversal": [0, 5],
    "file": [0],
    "directory": [0, 9],
    "file_again": [0],
    "broken": [0],
    "recovered": [0, 7],
    "cut": [7],
    "full": [0, 7],
}


def compare(actual, expected):
    """Compare integer sequences, including the type of the identity check."""
    if not isinstance(actual, dict):
        return ["missing"]
    return [
        key
        for key in sorted(set(actual) | set(expected))
        if key not in actual
        or key not in expected
        or json.dumps(actual[key], allow_nan=False) != json.dumps(expected[key], allow_nan=False)
    ]


def behavior(rows):
    checks = previous.behavior(rows, protocol=trial)
    for key, results in checks["outcomes"].items():
        changed = []
        for i, earlier in enumerate(results["observed"]):
            other = rows["mutation", "", i][key].get("extra")
            failed = compare(other, EXTRA)
            if earlier["directory"] != previous.OUTSIDE:
                failed.append("parent_link")
            changed.append(failed)
        results["additional_failures"] = changed
        results["guard"] = results["guard"] and not any(changed)
    if not checks["outcomes"]["installed"]["guard"]:
        raise ValueError("Control failed the new mutation panel")
    return checks


def compatibility(meta, refresh):
    old = json.loads((refresh / "machine.json").read_text())
    if (
        meta["python"] != old["python"]
        or meta["overlay"]["tests"] != old["overlay"]["tests"]
        or any(
            meta["overlay"]["builds"][arm] != old["overlay"]["builds"][arm]
            for arm in ("previous", "installed", "LK")
        )
    ):
        raise ValueError("Historical source, runtime or comparison changed")


def study(out, refresh):
    meta, rows = trial.read(out)
    compatibility(meta, refresh)
    checks = behavior(rows)
    return {
        "launches": sum(map(len, rows.values())),
        "checks": checks,
        "layouts": {
            x: previous.timing(rows, x, checks["outcomes"], protocol=trial)
            for x in trial.rt.LAYOUTS
        },
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/live"))
    cli.add_argument("--refresh", type=Path, default=Path("results/refresh"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    doc = study(args.out, args.refresh)
    path = args.out / "study.json"
    if args.verify:
        if json.loads(path.read_text()) != doc:
            raise ValueError("Changed analysis")
    else:
        with path.open("x") as f:
            json.dump(doc, f, allow_nan=False, indent=2)
            f.write("\n")
    print(doc["launches"], doc["checks"]["stable"])
    for name, row in doc["checks"]["outcomes"].items():
        print(name, row["guard"], row["additional_failures"])
    for layout, d in doc["layouts"].items():
        print(
            layout,
            d["alarm"],
            d["marked"].get("mask"),
            d["marked"].get("level"),
            d.get("held_level"),
            d["primary_supported"],
        )


if __name__ == "__main__":
    main()
