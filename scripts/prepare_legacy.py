"""Link verified AMTrace inputs into the directory expected by the original five stages."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

from fetch_data import AM_METRICS, ROOT, digest, fetch


def prepare(src: Path, dst: Path) -> None:
    fetch("amtrace", src, verify=True)
    dst.parent.mkdir(exist_ok=True, parents=True)
    if src.resolve() == dst.resolve():
        return
    if dst.is_symlink():
        raise FileExistsError(f"{dst} already points elsewhere.")
    dst.mkdir(exist_ok=True)
    manifest = json.loads((ROOT / "manifests/amtrace.json").read_text())
    for name, expected in manifest.items():
        if name.startswith(AM_METRICS + ".part-"):
            continue
        target = dst / name
        if target.exists():
            if digest(target) != expected:
                raise FileExistsError(f"Unexpected existing file {target}")
            continue
        try:
            os.link(src / name, target)
        except (OSError, NotImplementedError):
            # Cross-volume copies, including Windows. Never overwrite a file.
            with (src / name).open("rb") as reader, target.open("xb") as writer:
                shutil.copyfileobj(reader, writer)
    fetch("amtrace", dst, verify=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=ROOT / "data" / "amtrace")
    args = p.parse_args()
    prepare(args.data, ROOT / "runtime" / "OS-dataset" / "AMTrace-v2 Complex" / "output")
