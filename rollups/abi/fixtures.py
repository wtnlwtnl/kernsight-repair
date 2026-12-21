"""Retrieve the Rust test fixtures in a private directory. Do not run upstream scripts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from assets import fetch, sha256

HERE = Path(__file__).resolve().parent
REV = "c99bff8cd92cfc7545121db13506095828082138"
SOURCES = {
    "minicore": "auxiliary/minicore.rs",
    "assembly": "assembly-llvm/win32-byte-count-suffix.rs",
    "codegen": "codegen-llvm/msvc-x86-callconv-byte-count.rs",
    "lto": "run-make/msvc-lto-preserve-symbols/lib.rs",
    "lto_spec": "run-make/msvc-lto-preserve-symbols/rmake.rs",
}


def obtain(path, record=False):
    result = {}
    path.mkdir(exist_ok=True, parents=True)
    for name, where in SOURCES.items():
        url = f"https://raw.githubusercontent.com/rust-lang/rust/{REV}/tests/{where}"
        target = path / f"{name}.rs"
        if not target.is_file():
            fetch(target, url)
        result[name] = dict(url=url, sha256=sha256(target))
    if record:
        (path / "fixtures.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    elif result != json.loads((HERE / "fixtures.json").read_bytes()):
        raise ValueError("upstream fixture mismatch")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    obtain(args.destination, args.record)
