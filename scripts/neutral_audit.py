"""Match all 325 fees across independently constructed finite automata."""

from __future__ import annotations

import argparse
import hashlib
import json
from fractions import Fraction
from pathlib import Path


def compare(root, raw):
    p = json.loads((root / "proof.json").read_bytes())
    table = {}
    for line in raw.decode().splitlines():
        name, *values = line.split()
        if name in table:
            raise ValueError("Duplicate result")
        table[name] = list(map(int, values))
    paths = table.pop("witness")
    if paths != [392, 392]:
        raise ValueError("Bad path count")
    (states,) = table.pop("states")
    if states != 178862:
        raise ValueError("Different window representation")
    expected = {
        f"{method}-{kind}": entries[kind]["fees"]
        for method, entries in p["charges"].items()
        for kind in ("revised", "immediate", "binary")
    }
    expected.update({"without-" + name: row["fees"] for name, row in p["remove_one"].items()})
    if table.keys() != expected.keys() or len(expected) != 13:
        raise ValueError("Missing procedure")
    for k, v in expected.items():
        values = [Fraction(x, 1 << 50) for x in table[k]]
        if len(values) != 25 or values != [Fraction(*x) for x in v]:
            raise ValueError("Different charges for " + k)
    return {
        "run_states": p["nodes"],
        "literal_states": states,
        "charges": len(table) * 25,
        "error_paths": paths[-1],
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--source", type=Path)
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    report = a.out / "literal.txt"
    if not (a.source or a.verify):
        p.error("Need a separate checker output")
    raw = (a.source or report).read_bytes()
    result = compare(a.out, raw)
    if a.verify:
        if report.read_bytes() != raw:
            raise ValueError("Changed checker output")
    else:
        with report.open("xb") as f:
            f.write(raw)
    print(result)


if __name__ == "__main__":
    main()
