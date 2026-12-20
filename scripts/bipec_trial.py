"""Prepare or replay an unmodified change-point implementation on rolling CSV prefixes."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import otava_trial as original
import requests

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "manifests" / "bipec.json"
LOCK = MANIFEST.with_suffix(".lock")
WORKER = Path(__file__).resolve().with_name("bipec_child.py")
ARCHIVE = "prefixes.jsonl.gz"
SOURCES = tuple(original.COUNTS)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def identity():
    return {
        path.name: sha(path)
        for path in (Path(__file__), WORKER, Path(original.__file__), MANIFEST, LOCK)
    }


def recover(folder, fetch=False):
    cfg = json.loads(MANIFEST.read_text())
    prefix = f"https://raw.githubusercontent.com/{cfg['repo']}/{cfg['revision']}/"
    if fetch:
        folder.mkdir(exist_ok=True, parents=True)
    for name, signature in cfg["sha256"].items():
        path = folder / name
        if fetch and not path.exists():
            request = requests.get(prefix + name, timeout=45)
            request.raise_for_status()
            if hashlib.sha256(request.content).hexdigest() != signature:
                raise ValueError(f"Different upstream file {name}")
            with path.open("xb") as f:
                f.write(request.content)
        if sha(path) != signature:
            raise ValueError(f"Incorrect code {path}")
    return cfg


def check(meta):
    if (
        meta["code"] != identity()
        or not meta["python"].startswith("3.10.")
        or meta["implementation"] != json.loads(MANIFEST.read_text())
        or len(meta["cpu"]) != 1
    ):
        raise ValueError("Changed detector version or trial definition")


@contextmanager
def worker(py, folder, cache):
    cache.mkdir(exist_ok=True, parents=True)
    with subprocess.Popen(
        [py.absolute(), "-B", "-I", WORKER, folder.absolute(), MANIFEST],
        cwd=cache,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env={
            "PATH": os.defpath,
            "MPLCONFIGDIR": str(cache.absolute()),
            "XDG_CACHE_HOME": str(cache.absolute()),
            "MPLBACKEND": "Agg",
            "LC_ALL": "C.UTF-8",
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
        },
    ) as p:

        def receive():
            line = p.stdout.readline()
            if not line:
                raise RuntimeError("Detector worker stopped")
            return json.loads(line)

        header = receive()
        meta = {
            "code": identity(),
            "cpu": sorted(os.sched_getaffinity(0)),
            "python": header.pop("python"),
            "implementation": header,
        }
        check(meta)

        def compute(values, positions):
            message = json.dumps(
                [values.tolist(), positions], allow_nan=False, separators=(",", ":")
            )
            p.stdin.write(message + "\n")
            p.stdin.flush()
            return receive()

        try:
            yield meta, compute
        finally:
            p.stdin.close()
            if p.wait(timeout=20) != 0:
                raise RuntimeError("Detector failed")


def validate(ratios, positions, doc):
    if (
        type(doc["ns"]) is not int
        or doc["ns"] <= 0
        or len(set(positions)) != len(positions)
        or len(positions) * ratios.shape[1] != doc["calls"]
        or not np.isfinite(ratios).all()
        or np.min(ratios) <= 0
        or any(not 16 <= pos < len(ratios) for pos in positions)
    ):
        raise ValueError("Different requests or invalid timing")
    constant = 0
    for col in ratios.T:
        identical = np.logical_and.accumulate(col == col[0])
        constant += int(np.sum(identical[positions]))
    if constant != doc["constant"]:
        raise ValueError("Changed constant prefixes")
    seen = set()
    for name in ("points", "errors"):
        for pos, col, pt in doc[name]:
            if (
                type(pos) is not int
                or pos not in positions
                or type(col) is not int
                or not 0 <= col < ratios.shape[1]
                or (pos, col) in seen
            ):
                raise ValueError("Different position or duplicate answer")
            seen.add((pos, col))
            if name == "errors":
                if not isinstance(pt, str) or not pt:
                    raise ValueError("Missing exception class")
            elif (
                not pt
                or pt != sorted(set(pt))
                or any(type(p) is not int or not 0 < p <= pos for p in pt)
            ):
                raise ValueError("Invalid returned locations")


def questions(root):
    for source in SOURCES:
        count = 0
        for spec, st, other in original.inputs(root, source):
            key, _ = original.request(spec, source, st)
            yield key, original.channels(st), spec, st, other
            count += 1
        if count != original.COUNTS[source]:
            raise ValueError("Changed trace count")


def stream(root, out):
    check(json.loads((out / "machine.json").read_text()))
    with gzip.open(out / ARCHIVE, "rt") as f:
        for record, line in zip(questions(root), f, strict=True):
            key, arr = record[:2]
            result = json.loads(line)
            if result["key"] != key:
                raise ValueError("Different trajectory")
            validate(arr, list(range(16, len(arr))), result["response"])
            yield (*record, result["response"])


def measure(root, out, py, folder, resume, check_only):
    out.mkdir(parents=True, exist_ok=True)
    info = out / "machine.json"
    progress = out / "progress.jsonl"
    with worker(py, folder, out / "mpl") as (meta, compute):
        if check_only:
            v = np.random.default_rng(19236).uniform(0.99, 1.01, size=(40, 2))
            v[20:, :] += 1
            samples = [19, 24, 29, 34, 39]
            proof = compute(v, samples)
            validate(v, samples, proof)
            if proof["errors"] or not proof["points"]:
                raise ValueError("Expected positive control")
            print("Verified environment", meta["python"], proof["points"])
            return
        if (out / ARCHIVE).exists():
            raise FileExistsError("Completed results already archived")
        if resume:
            if json.loads(info.read_text()) != meta:
                raise ValueError("Cannot continue in a different environment")
            old = [json.loads(line) for line in progress.read_text().splitlines()]
        else:
            old = []
            with info.open("x") as f:
                f.write(json.dumps(meta, indent=2) + "\n")
        start = time.perf_counter()
        done = 0
        with progress.open("a" if resume else "x") as f:
            for key, arr, *_ in questions(root):
                positions = list(range(16, len(arr)))
                if done < len(old):
                    row = old[done]
                    if row["key"] != key:
                        raise ValueError("Mismatched resumed case")
                    result = row["response"]
                else:
                    result = compute(arr, positions)
                    row = {"key": key, "response": result}
                validate(arr, positions, result)
                if done >= len(old):
                    f.write(json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                done += 1
                if done % 40 == 0 or result["errors"]:
                    print(
                        done,
                        key[:2],
                        len(result["errors"]),
                        round(time.perf_counter() - start, 1),
                        flush=True,
                    )
        if done < len(old):
            raise ValueError("Trailing extra cases")
        temp = out / "prefix.partial"
        temp.write_bytes(gzip.compress(progress.read_bytes(), mtime=0))
        temp.replace(out / ARCHIVE)
        print("Traces", done)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/bipec"))
    cli.add_argument("--source", type=Path, default=Path("data/bipec/src"))
    cli.add_argument("--python", type=Path, default=Path("runs/bipec-env/bin/python"))
    cli.add_argument("--fetch", action="store_true")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--resume", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--verify-source", action="store_true")
    args = cli.parse_args()
    recover(args.source, args.fetch)
    if not args.verify_source:
        measure(args.root, args.out, args.python, args.source, args.resume, args.check)
    else:
        print("Verified source texts")


if __name__ == "__main__":
    main()
