"""Download a trusted Zenodo telemetry snapshot, retaining completed ranges for restart."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

MANIFEST = Path(__file__).resolve().parents[1] / "manifests/propagation.json"
BLOCK = 64 << 20


def verify(path, spec):
    if path.stat().st_size != spec["bytes"]:
        raise ValueError(f"Wrong size for {path}")
    hasher = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            hasher.update(chunk)
    if hasher.hexdigest() != spec["sha256"]:
        raise ValueError(f"Unexpected checksum for {path}. Keep it separate and retry.")


def collect(part, spec, start, stop):
    """Collect one disjoint range [start,stop). Only return after flushing its bytes."""
    headers = {"Range": f"bytes={start}-{stop - 1}", "Accept-Encoding": "identity"}
    expected = f"bytes {start}-{stop - 1}/{spec['bytes']}"
    for attempt in range(6):
        try:
            with requests.get(spec["url"], headers=headers, timeout=(25, 150), stream=True) as r:
                if r.status_code in (429, 503) and attempt < 5:
                    delay = r.headers.get("Retry-After", "60")
                    time.sleep(max(30, int(delay)) if delay.isdigit() else 60)
                    continue
                r.raise_for_status()
                if r.status_code != 206 or r.headers.get("Content-Range") != expected:
                    raise ValueError("The server did not return the requested range")
                h = hashlib.sha256()
                written = 0
                with part.open("r+b") as f:
                    f.seek(start)
                    for data in r.iter_content(256 << 10):
                        written += len(data)
                        if start + written > stop:
                            raise ValueError("Excess bytes")
                        h.update(data)
                        f.write(data)
                    if start + written != stop:
                        raise ValueError("Incomplete range")
                return h.hexdigest()
        except (requests.RequestException, ValueError):
            if attempt == 5:
                raise
            time.sleep(2**attempt)
    raise RuntimeError("Download interrupted")


def download(folder, spec, jobs=2, verify_only=False):
    if not spec["sha256"]:
        raise ValueError("Manifest lacks the archive hash")
    target = folder / spec["name"]
    if target.exists() or verify_only:
        verify(target, spec)
        return target
    folder.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".download")
    state = part.with_suffix(".ranges.json")
    offset = {}
    if state.exists() and not part.exists():
        raise ValueError("Missing partial data file")
    if part.exists():
        if part.stat().st_size != spec["bytes"]:
            raise ValueError("Wrong partial file size")
        if state.exists():
            prev = json.loads(state.read_text())
            if prev["sha256"] != spec["sha256"] or prev["block"] != BLOCK:
                raise ValueError("Snapshot or range size changed. Choose a new path.")
            offset = prev["ranges"]
    else:
        if shutil.disk_usage(folder).free < spec["bytes"] + (256 << 20):
            raise OSError("Not enough disk space for the full snapshot")
        with part.open("xb") as f:
            f.truncate(spec["bytes"])
    rem = {}
    total = 0
    with part.open("rb") as f:
        for i in range(0, spec["bytes"], BLOCK):
            total += 1
            end = min(i + BLOCK, spec["bytes"])
            if str(i) in offset:
                f.seek(i)
                if hashlib.sha256(f.read(end - i)).hexdigest() == offset[str(i)]:
                    continue
            rem[i] = end
    print(target.name, total - len(rem), "of", total, "ranges already checked", flush=True)
    with ThreadPoolExecutor(jobs) as pool:
        pending = {pool.submit(collect, part, spec, i, j): i for i, j in rem.items()}
        for future in as_completed(pending):
            i = pending[future]
            offset[str(i)] = future.result()
            tmp = state.with_suffix(".partial")
            tmp.write_text(
                json.dumps(
                    {"sha256": spec["sha256"], "block": BLOCK, "ranges": offset}, sort_keys=True
                )
                + "\n"
            )
            os.replace(tmp, state)
            print(len(offset), "of", total, "ranges stored", flush=True)
    verify(part, spec)
    if target.exists():
        raise FileExistsError("Another process installed the snapshot")
    os.replace(part, target)
    state.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/rcabench"))
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--sample", action="store_true")
    parser.add_argument("--jobs", type=int, default=2, choices=(1, 2))
    args = parser.parse_args()
    key = "sample" if args.sample else "full"
    spec = json.loads(MANIFEST.read_text())[key]
    print("Verified", download(args.data, spec, args.jobs, args.verify_only))
