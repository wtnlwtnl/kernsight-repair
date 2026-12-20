"""Invoke the stock Apache Otava change-point function on every observation prefix."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import subprocess
import time
from pathlib import Path

import catalog_trial as io
import numpy as np
import path_trial as pt
import replication_study as rep

from kernsight.monitor import Stream

HERE = Path(__file__).resolve().parent
WORKER = HERE / "otava_worker.py"
COUNTS = {"discovery": 504, "original": 448, "one": 448, "paths": 1152}
NAMES = ("job", "job5", "hunter", "hunter5")


def identity(source):
    files = (Path(__file__).resolve(), WORKER, HERE.parent / "manifests" / "otava.json")
    return {
        "source": source,
        "count": COUNTS[source],
        "protocol": {
            p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for p in files
        },
    }


def inputs(root, source):
    if source == "paths":
        for s, doc, cut, guard, data in pt.stream(root / "paths"):
            yield s, data[0].stream, (doc, cut, guard, data)
    else:
        cutoff = json.loads((root / "monitors/calibration.json").read_text())["cutoffs"]["95"][
            "combined"
        ]["cusum"]
        for s, (trace, rows, held) in rep.cases(root, source):
            yield s, Stream.from_records(trace), (cutoff, rows, held)


def channels(st):
    total = st.times.sum(axis=1) / st.expected.sum(axis=1)
    return np.column_stack((total, st.times / st.expected))


def request(s, source, st):
    ratios = channels(st)
    message = json.dumps(ratios.tolist(), allow_nan=False, separators=(",", ":"))
    key = [source, s["index"], hashlib.sha256(message.encode()).hexdigest()]
    return key, message


def readings(line, shape):
    n, d = shape
    at = dict.fromkeys(NAMES)
    seen = set()
    if type(line["ns"]) is not int or line["ns"] <= 0:
        raise ValueError("Invalid duration")
    for pos, col, split, change in line["points"]:
        if not (
            all(type(v) is int for v in (pos, col, split))
            and 16 <= split <= pos < n
            and 0 <= col < d
            and type(change) is float
            and math.isfinite(change)
            and change > -1
            and (pos, col, split) not in seen
        ):
            raise ValueError("Repeated split or invalid prefix")
        seen.add((pos, col, split))
        for key in NAMES:
            if (
                (col == 0 or key.startswith("hunter"))
                and change > (0.05 if key.endswith("5") else 0)
                and (at[key] is None or at[key] > pos)
            ):
                at[key] = pos
    return at


def collect(source, root, out, python, resume, verify):
    out.mkdir(parents=True, exist_ok=True)
    path = out / (source + ".jsonl.gz")
    if path.exists() and not verify:
        raise FileExistsError(path)
    checkpoint = out / ("journal-" + source)
    if not verify:
        checkpoint.mkdir(exist_ok=resume)
        meta = checkpoint / "identity.json"
        if meta.exists():
            if json.loads(meta.read_text()) != identity(source):
                raise ValueError("Different worker")
        else:
            meta.write_text(json.dumps(identity(source)))
    previous = []
    if verify:
        with gzip.open(path, "rt") as f:
            if json.loads(next(f)) != identity(source):
                raise ValueError("Different metadata")
            previous = [json.loads(line) for line in f]
        if len(previous) != COUNTS[source]:
            raise ValueError("Missing cases")
    started = time.perf_counter()
    env = dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    answers = []
    with subprocess.Popen(
        [python, "-I", "-B", WORKER],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env=env,
    ) as p:
        try:
            for i, (s, st, _) in enumerate(inputs(root, source)):
                key, message = request(s, source, st)
                f = checkpoint / f"{i:04}.json"
                if not verify and resume and f.exists():
                    line = json.loads(f.read_text())
                else:
                    p.stdin.write(message + "\n")
                    p.stdin.flush()
                    line = {"key": key, **json.loads(p.stdout.readline())}
                    if verify and (
                        line["points"] != previous[i]["points"] or previous[i]["key"] != key
                    ):
                        raise ValueError("Cannot reproduce recorded splits")
                    if not verify:
                        tmp = f.with_suffix(".part")
                        tmp.write_text(json.dumps(line, allow_nan=False))
                        tmp.replace(f)
                if line["key"] != key:
                    raise ValueError("Different array")
                readings(line, channels(st).shape)
                answers.append(line)
                if (i + 1) % 32 == 0:
                    print(
                        source,
                        i + 1,
                        "of",
                        COUNTS[source],
                        round(time.perf_counter() - started, 2),
                        flush=True,
                    )
        finally:
            p.stdin.close()
        if p.wait() != 0 or len(answers) != COUNTS[source]:
            raise ValueError("Incomplete prefix replay")
    if not verify:
        io.save_chunk(path, [identity(source), *answers])
    print(source, len(answers), "checked", flush=True)


def stream(root, out, source):
    n = 0
    with gzip.open(out / (source + ".jsonl.gz"), "rt") as f:
        if json.loads(next(f)) != identity(source):
            raise ValueError("Different protocol")
        for line, (s, st, extra) in zip(f, inputs(root, source), strict=True):
            row = json.loads(line)
            if row["key"] != request(s, source, st)[0]:
                raise ValueError("Changed channels")
            n += 1
            yield s, st, extra, row, readings(row, channels(st).shape)
    if n != COUNTS[source]:
        raise ValueError("Incomplete set")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=COUNTS, required=True)
    parser.add_argument("--root", type=Path, default=Path("results"))
    parser.add_argument("--out", type=Path, default=Path("runs/otava"))
    parser.add_argument("--python", type=Path, required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--verify-source", action="store_true")
    group.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    collect(args.source, args.root, args.out, args.python, args.resume, args.verify_source)


if __name__ == "__main__":
    main()
