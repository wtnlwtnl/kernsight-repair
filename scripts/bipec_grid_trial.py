"""Run the BIPeC resolution and penalty check without overwriting the defaults."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

import bipec_trial as bi
import mongo_trial as mongo
import numpy as np
from bipec_grid_child import PENALTIES

SOURCE = Path(__file__).resolve()
CHILD = SOURCE.with_name("bipec_grid_child.py")
RAW = "scans.jsonl.gz"
TAGS = tuple(str(k) for k in PENALTIES)


def identity(root):
    return {
        **bi.identity(),
        **mongo.identity(root / "mongo"),
        SOURCE.name: bi.sha(SOURCE),
        CHILD.name: bi.sha(CHILD),
    }


def check(root, info):
    expected = dict(bi.identity())
    del expected[bi.WORKER.name]
    expected[CHILD.name] = bi.sha(CHILD)
    if (
        info["files"] != identity(root)
        or info["process"]["code"] != expected
        or not info["process"]["python"].startswith("3.10.")
        or info["process"]["implementation"] != json.loads(bi.MANIFEST.read_text())
        or len(info["process"]["cpu"]) != 1
        or info["penalties"] != list(PENALTIES)
        or info["jump"] != 1
    ):
        raise ValueError("Changed source, child, detector, trial, CPU or penalties")


@contextmanager
def worker(root, py, folder, cache):
    # Reuse the single-process I/O and isolation API. Only worker startup reads
    # WORKER. Restore it before opening the original data or validating anything.
    with ExitStack() as stack:
        with patch.object(bi, "WORKER", CHILD):
            header, compute = stack.enter_context(bi.worker(py, folder, cache))
        info = {
            "files": identity(root),
            "process": header,
            "penalties": list(PENALTIES),
            "jump": 1,
        }
        check(root, info)
        yield info, compute


def requests(root):
    for key, arr, *_ in bi.questions(root):
        yield ["job", key], arr, list(range(16, len(arr)))
    for row in mongo.cohort.load(root / "mongo"):
        for tag, x, positions in mongo.windows(row):
            if tag != "long":
                yield [tag, row["id"]], mongo.normalize(x), positions


def validate(key, arr, positions, row):
    if row["key"] != key or tuple(row["response"]) != TAGS:
        raise ValueError("Unexpected case, duplicate case or missing penalty")
    for ans in row["response"].values():
        bi.validate(arr, positions, ans)


def toy(compute):
    v = np.random.default_rng(19236).uniform(0.99, 1.01, size=(40, 2))
    v[19:, :] += 1
    samples = [18, 24, 29, 34, 39]
    answers = compute(v, samples)
    validate(["toy"], v, samples, {"key": ["toy"], "response": answers})
    for ans in answers.values():
        if ans["errors"] or [39, 0, [19]] not in ans["points"]:
            raise ValueError("Expected split at off-grid position 19")
    print({k: v["points"] for k, v in answers.items()})


def trial(args):
    start = time.monotonic()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    meta = out / "machine.json"
    path = out / "journal.jsonl"
    if (out / RAW).exists() or (not args.resume and (meta.exists() or path.exists())):
        raise FileExistsError("Use a fresh directory or resume an unfinished grid run")
    bi.recover(args.source)
    with worker(args.root, args.python, args.source, out / "cache") as (machine, compute):
        if args.check:
            toy(compute)
            return
        if args.resume:
            if json.loads(meta.read_text()) != machine:
                raise ValueError("Changed environment")
        else:
            with meta.open("x") as f:
                f.write(json.dumps(machine, indent=2) + "\n")
        done = 0
        with ExitStack() as stack:
            prev = iter(())
            if args.resume:
                before = stack.enter_context(path.open())
                size = path.stat().st_size

                def snapshot():
                    while before.tell() < size:
                        yield json.loads(before.readline())

                prev = snapshot()
            journal = stack.enter_context(path.open("a" if args.resume else "x"))
            for key, arr, positions in requests(args.root):
                row = next(prev, None)
                fresh = row is None
                if fresh:
                    row = {"key": key, "response": compute(arr, positions)}
                validate(key, arr, positions, row)
                if fresh:
                    journal.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
                    journal.flush()
                    os.fsync(journal.fileno())
                done += 1
                if done % 100 == 0:
                    print(done, key[0], round(time.monotonic() - start, 2), flush=True)
            if next(prev, None) is not None:
                raise ValueError("Trailing extra responses")
    if done != 2552 + 8079 + 3977:
        raise ValueError("Grid study has missing requests")
    temp = out / "scans.partial"
    with (
        path.open("rb") as src,
        temp.open("wb") as dest,
        gzip.GzipFile(fileobj=dest, mode="wb", mtime=0, filename="") as z,
    ):
        shutil.copyfileobj(src, z)
    temp.replace(out / RAW)
    print("Sequences", done)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/bipec-grid"))
    cli.add_argument("--python", type=Path, default=Path("runs/bipec-env/bin/python"))
    cli.add_argument("--source", type=Path, default=Path("data/bipec/src"))
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--resume", action="store_true")
    trial(cli.parse_args())


if __name__ == "__main__":
    main()
