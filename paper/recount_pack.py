"""Create a self-contained, reproducible ZIP with a strict inclusion list."""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FILES = {
    "README.md": HERE / "recount.md",
    "scripts/recount.py": ROOT / "scripts/recount.py",
    "deadlines.html": HERE / "deadlines.html",
    "scripts/crossing_check.py": ROOT / "scripts/crossing_check.py",
    "results/balance/crossings.jsonl.gz": ROOT / "results/balance/crossings.jsonl.gz",
    **{
        "results/" + p: ROOT / "results" / p
        for p in (
            "mixed/mixed.jsonl.gz",
            "physical/physical.jsonl.gz",
            "replication/replication.jsonl.gz",
            "policies/discovery.json.gz",
            "policies/original.json.gz",
            "policies/one.json.gz",
        )
    },
}


def make(dest):
    checks = []
    with zipfile.ZipFile(dest, "x") as bundle:
        for path, file in sorted(FILES.items()):
            if not file.is_file() or file.is_symlink():
                raise ValueError(f"Missing regular input {path}")
            payload = file.read_bytes()
            checks.append(f"{hashlib.sha256(payload).hexdigest()}  {path}\n")
            bundle.writestr(zipfile.ZipInfo(path), payload)
        bundle.writestr(zipfile.ZipInfo("SHA256SUMS"), "".join(checks).encode())


def check(source):
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        expected = work / "recount.zip"
        make(expected)
        if source.read_bytes() != expected.read_bytes():
            raise ValueError("Outdated replay package")
        with zipfile.ZipFile(expected) as f:
            f.extractall(work)
        subprocess.run(
            [sys.executable, "-I", "-S", "scripts/recount.py", "--csv", "observed.csv"],
            cwd=work,
            check=True,
        )
        if len((work / "observed.csv").read_text().splitlines()) != 1129:
            raise ValueError("Missing output rows")
        subprocess.run(
            [sys.executable, "-I", "-S", "scripts/crossing_check.py", "--csv", "tickets.csv"],
            cwd=work,
            check=True,
        )
        if len((work / "tickets.csv").read_text().splitlines()) != 1833:
            raise ValueError("Missing matched timing rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "recount.zip")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        make(args.out)
    check(args.out)
