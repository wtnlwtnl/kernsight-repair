"""Fetch and verify the two required files of Cardoen's 22 May 2026 snapshot."""

from __future__ import annotations

import argparse
from pathlib import Path

from fetch_propagation import download
from workflow_history import ARCHIVE

BASE = "https://zenodo.org/api/records/20340547/files/"
SUMS = {
    "workflows.csv.gz": "ba94d4b960d38d380fb1e3149c0859ed17d4fc0512ed7950521db24090cb34cf",
    "workflows.tar.gz": "d75e570aa853d6d3330c2993312ec067967ac2991d4435f2efd9a2c674e87198",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/workflows"))
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    for name, sha in SUMS.items():
        spec = {
            "name": name,
            "sha256": sha,
            "bytes": ARCHIVE[name][0],
            "url": BASE + name + "/content",
        }
        print("Verified", download(args.data, spec, verify_only=args.verify_only))


if __name__ == "__main__":
    main()
