"""Power limits on a fixed, explicitly constructed submodel. See docs/limits.md."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from kernsight import limits


def equal(x, y):
    if type(x) is not type(y):
        return False
    if isinstance(x, dict):
        return x.keys() == y.keys() and all(equal(x[k], y[k]) for k in x)
    if isinstance(x, list):
        return len(x) == len(y) and all(equal(a, b) for a, b in zip(x, y, strict=True))
    if isinstance(x, float):
        return math.isclose(x, y, abs_tol=1e-14, rel_tol=1e-13)
    return x == y


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("runs"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    doc = limits.census()
    file = args.root / "power.json"
    if args.verify:
        if not equal(doc, json.loads(file.read_text())):
            raise ValueError("Theoretical limits changed")
    else:
        args.root.mkdir(parents=True, exist_ok=True)
        with file.open("x") as f:
            json.dump(doc, f, indent=2, allow_nan=False)
            f.write("\n")
    for label, result in doc["widths"].items():
        print(label, result)


if __name__ == "__main__":
    main()
