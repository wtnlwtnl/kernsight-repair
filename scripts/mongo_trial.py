"""Score archived, triaged MongoDB change candidates without passing labels to detectors."""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import bipec_trial as bi
import mongo_data as cohort
import numpy as np

HERE = Path(__file__).resolve().parent
OTAVA = HERE.parent / "manifests" / "otava.json"
CHILD = HERE / "mongo_child.py"
RAW = "scans.jsonl.gz"


def identity(root):
    files = [
        Path(__file__),
        CHILD,
        Path(cohort.__file__),
        Path(bi.__file__),
        HERE / "otava_worker.py",
        OTAVA,
        root / "windows.jsonl.gz",
        root / "cohort.json",
    ]
    return {p.name: bi.sha(p) for p in files}


def check(root, machine):
    bi.check(machine["bipec"])
    if (
        machine["protocol"] != identity(root)
        or machine["otava"]["implementation"] != json.loads(OTAVA.read_text())
        or not machine["otava"]["python"].startswith("3.")
    ):
        raise ValueError("Changed code, environment or release")


def orient(row):
    return -1 if row["metric"] in cohort.RATES else 1


def windows(row):
    """Map a label-blind series to fixed ratios. Only the secondary stratum uses stored signs."""
    x = np.asarray(row["values"], dtype=np.float64)
    short = x[-36:]
    yield "short", short, [35]
    if len(x) == 412:
        yield "long", x, [411]
    if row["percent_change"] * orient(row) > 0:
        yield "first", short if orient(row) == 1 else 1 / short, list(range(16, 36))


def normalize(x):
    ratio = (x / np.median(x[:16]))[:, None]
    if not np.isfinite(ratio).all() or ratio.min() <= 0:
        raise ValueError("Invalid ratio")
    return ratio


@contextmanager
def otava(py):
    with subprocess.Popen(
        [py.absolute(), "-I", "-B", CHILD],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env={
            "PATH": os.defpath,
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "LC_ALL": "C.UTF-8",
        },
        text=True,
    ) as p:

        def receive():
            payload = p.stdout.readline()
            if not payload:
                raise RuntimeError("Otava stopped")
            return json.loads(payload)

        meta = {**receive(), "implementation": json.loads(OTAVA.read_text())}

        def compute(ratio, positions):
            p.stdin.write(
                json.dumps([ratio.tolist(), positions], allow_nan=False, separators=(",", ":"))
                + "\n"
            )
            p.stdin.flush()
            return receive()

        try:
            yield meta, compute
        finally:
            p.stdin.close()
            if p.wait(timeout=20):
                raise RuntimeError("Otava failed")


def validate(ratio, pos, answer):
    if set(answer) != {"bipec", "otava"}:
        raise ValueError("Detector omission")
    for result in answer.values():
        bi.validate(ratio, pos, result)
        if result["points"] != sorted(result["points"]):
            raise ValueError("Unordered detection prefixes")
    doc = answer["otava"]
    for (t, _, at), (when, change) in zip(doc["points"], doc["forward"], strict=True):
        if (
            t != when
            or len(at) != len(change)
            or not all(math.isfinite(z) and z >= -1 for z in change)
        ):
            raise ValueError("Unaligned change series")


def inspect(row, record):
    if record["id"] != row["id"] or set(record["results"]) != {k for k, _, _ in windows(row)}:
        raise ValueError("Wrong archive row or comparison")
    for k, x, pos in windows(row):
        validate(normalize(x), pos, record["results"][k])


def run(args):
    start = time.monotonic()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    path = out / "machine.json"
    journal = out / "journal.jsonl"
    if (out / RAW).exists() or (not args.resume and (path.exists() or journal.exists())):
        raise FileExistsError("Use a fresh output or resume an interrupted study")
    rows = cohort.load(args.root)
    bi.recover(args.source, args.fetch)
    with (
        bi.worker(args.bipec, args.source, out / "cache") as (bc, compute),
        otava(args.otava) as (oc, other),
    ):
        current = {"protocol": identity(args.root), "bipec": bc, "otava": oc}
        check(args.root, current)
        if args.check:
            for length in (36, 412):
                test = normalize(np.array([1.0] * (length - 12) + [2.0] * 12))
                pos = list(range(16, 36)) if length == 36 else [411]
                obs = {"bipec": compute(test, pos), "otava": other(test, pos)}
                validate(test, pos, obs)
                print(length, {k: v["points"][-1:] for k, v in obs.items()})
            return
        if path.exists():
            if json.loads(path.read_text()) != current:
                raise ValueError("Changed environment")
        else:
            with path.open("x") as f:
                json.dump(current, f, indent=2, sort_keys=True)
                f.write("\n")
        with journal.open("a+b") as f:
            f.seek(0)
            for i, row in enumerate(rows):
                offset = f.tell()
                line = f.readline()
                if line.endswith(b"\n"):
                    inspect(row, json.loads(line))
                    continue
                if line:
                    f.truncate(offset)
                    f.seek(offset)
                result = {}
                for key, x, pos in windows(row):
                    ratio = normalize(x)
                    result[key] = {"bipec": compute(ratio, pos), "otava": other(ratio, pos)}
                record = {"id": row["id"], "results": result}
                inspect(row, record)
                f.write(
                    (json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n").encode()
                )
                f.flush()
                if i % 100 == 0:
                    print(i, len(rows), round(time.monotonic() - start, 1), flush=True)
            if f.read(1):
                raise ValueError("Excess records")
    with (
        journal.open("rb") as src,
        (out / RAW).open("xb") as dest,
        gzip.GzipFile(fileobj=dest, mode="wb", mtime=0) as gz,
    ):
        shutil.copyfileobj(src, gz)
    print("complete", len(rows), round(time.monotonic() - start, 1))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results/mongo"))
    cli.add_argument("--out", type=Path, default=Path("runs/mongo"))
    cli.add_argument("--source", type=Path, required=True)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--bipec", type=Path, required=True)
    cli.add_argument("--otava", type=Path, required=True)
    cli.add_argument("--resume", action="store_true")
    cli.add_argument("--check", action="store_true")
    run(cli.parse_args())


if __name__ == "__main__":
    main()
