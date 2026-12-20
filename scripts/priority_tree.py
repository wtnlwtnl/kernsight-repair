"""Optional C++17 cross-check for every priority game."""

import argparse
import json
from pathlib import Path

if __package__:
    from .order_tree_check import TARGETS, run
else:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from order_tree_check import TARGETS, run


def compare(output, proof):
    seen = {}
    for line in output.splitlines():
        k, b, leaves, nodes, moves = map(int, line.split())
        key = f"{k}_{b}"
        if key not in TARGETS or key in seen:
            raise ValueError("Unknown or duplicated game")
        # Per face a nonempty mask forces one label, the empty mask allows two.
        actions = ((1 << b) + 1) ** 2
        if moves % actions or not (0 < moves // actions < nodes):
            raise ValueError("Unexpected number of moves")
        if proof["pair_counts"][key] != leaves:
            raise ArithmeticError("Inconsistent priority count")
        seen[key] = {"leaves": leaves, "states": nodes, "branches": moves}
    if seen.keys() != TARGETS:
        raise ValueError("Missing enumeration")
    return seen


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/priority"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    proof = json.loads((args.out / "proof.json").read_text())
    result = compare(run(Path(__file__).with_suffix(".cpp")), proof)
    dest = args.out / "independent.json"
    if args.verify:
        if json.loads(dest.read_text()) != result:
            raise ValueError("Priority enumeration changed")
    else:
        with dest.open("x") as f:
            json.dump(result, f, indent=2, sort_keys=True)
            f.write("\n")
    print("Verified", len(result), "games on", sum(v["branches"] for v in result.values()), "moves")


if __name__ == "__main__":
    main()
