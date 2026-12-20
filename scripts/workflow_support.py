"""Emit a scratch index of eligible job sets per file pair, checking against the archived parse."""

from __future__ import annotations

import argparse
import gzip
import json
import subprocess
import tempfile
from pathlib import Path


def emit(checker, data, base, dest):
    if dest.exists():
        raise FileExistsError(dest)
    expected = json.loads(gzip.decompress((base / "projection.json.gz").read_bytes()))
    with tempfile.TemporaryDirectory(dir=dest.parent) as directory:
        merged = Path(directory) / "projection.json"
        detail = Path(directory) / "jobs.txt"
        subprocess.run([checker.resolve(), data, merged, detail], check=True)
        if expected != json.loads(merged.read_bytes()):
            raise ValueError("Go file-pair audit changed the original projection")
        detail.rename(dest)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data/workflows"))
    cli.add_argument("--checker", type=Path, default=Path("runs/workflowcheck"))
    cli.add_argument("--base", type=Path, default=Path("results/workflow-validation"))
    cli.add_argument("--out", type=Path, default=Path("runs/support.txt"))
    args = cli.parse_args()
    args.out.parent.mkdir(exist_ok=True, parents=True)
    emit(args.checker, args.data, args.base, args.out)
