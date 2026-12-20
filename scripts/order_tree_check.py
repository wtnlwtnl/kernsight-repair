"""Compare a separate C++ enumeration with the Python order-game certificate."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

SOURCE = Path(__file__).with_suffix(".cpp")
TARGETS = {"11_3", "11_4", "12_4"}


def compare(text, proof):
    seen = {}
    for line in text.splitlines():
        k, b, original, joint, nodes, moves = map(int, line.split())
        key = f"{k}_{b}"
        if key not in TARGETS or key in seen:
            raise ValueError(f"Different trial {key}")
        if proof["pair_counts"][key] != {"original": original, "joint": joint}:
            raise ArithmeticError(f"Inconsistent leaf counts for {key}")
        actions = 1 << (2 * b)
        if moves % actions or not (0 < moves // actions < nodes):
            raise ValueError(f"Unexpected number of moves for {key}")
        seen[key] = {"original": original, "joint": joint, "states": nodes, "branches": moves}
    if seen.keys() != TARGETS:
        raise ValueError("Missing order game")
    return seen


def run(source=SOURCE):
    with TemporaryDirectory(prefix="order-tree-") as tmp:
        exe = Path(tmp) / "game"
        subprocess.run(
            ["c++", "-std=c++17", "-O3", "-Wall", "-Wextra", "-pedantic", source, "-o", exe],
            check=True,
        )
        return subprocess.run([exe], stdout=subprocess.PIPE, text=True, check=True).stdout


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/order-range"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    proof = json.loads((args.out / "proof.json").read_text())
    result = compare(run(), proof)
    dest = args.out / "independent.json"
    if args.verify:
        if json.loads(dest.read_text()) != result:
            raise ValueError("Order-game enumeration changed")
    else:
        with dest.open("x") as f:
            json.dump(result, f, indent=2, sort_keys=True)
            f.write("\n")
    print("Verified", len(result), "games on", sum(v["branches"] for v in result.values()), "moves")


if __name__ == "__main__":
    main()
