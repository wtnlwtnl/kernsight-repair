"""Launch the pinned, single-CPU Polars engines in separate worker processes."""

from __future__ import annotations

import contextlib
import json
import os
import select
import subprocess
import sys
import tempfile
from pathlib import Path

from kernsight import engine_inputs as data

BASE = Path(__file__).resolve().parents[1]
LOCK = BASE / "manifests/polars.json"
VERSIONS = ("1.44.2", "2.0.0", "2.2.0")
SMOKE = (190669, 237071, 529013, *data.BOUNDARY)


def receive(worker):
    if not select.select([worker.stdout], [], [], 120)[0]:
        raise TimeoutError("Engine worker did not answer")
    line = worker.stdout.readline()
    if not line:
        raise RuntimeError(f"Engine stopped with status {worker.poll()}")
    return json.loads(line)


class Client:
    def __init__(self, worker, release):
        self.worker = worker
        self.env = receive(worker)
        if (
            self.env["polars"] != release
            or self.env["polars-runtime-32"] != release
            or self.env["threads"] != 1
            or self.env["numpy"] != "2.3.5"
            or self.env["python"] != list(sys.version_info[:3])
        ):
            raise ValueError("Unexpected installed version or engine mode")

    def block(self, keys, size, token, order, timed=False):
        self.worker.stdin.write(json.dumps([keys, size, token, order, timed]) + "\n")
        self.worker.stdin.flush()
        times, valid = receive(self.worker)
        if (
            len(times) != len(order)
            or len(valid) != len(order)
            or any(
                len(t) != len(keys)
                or len(v) != len(keys)
                or any(type(z) is not int or not (z > 0 if timed else z == 0) for z in t)
                or any(type(b) is not bool for b in v)
                for t, v in zip(times, valid, strict=True)
            )
        ):
            raise ValueError("Incomplete engine reply")
        return [token, list(order), times, valid]


@contextlib.contextmanager
def engine(root, release):
    if release not in VERSIONS or not sys.platform.startswith("linux"):
        raise ValueError("Expected a pinned Linux release")
    command = [
        str((root / release / "bin/python").absolute()),
        "-I",
        "-B",
        str(BASE / "scripts/engine_worker.py"),
    ]
    with tempfile.TemporaryDirectory() as temp:
        env = {k: v for k, v in os.environ.items() if not k.startswith("POLARS_")}
        env.update(
            HOME=temp,
            XDG_CACHE_HOME=temp,
            TMPDIR=temp,
            POLARS_MAX_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
            MKL_NUM_THREADS="1",
            OMP_NUM_THREADS="1",
        )
        worker = subprocess.Popen(
            command, cwd=temp, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        )
        try:
            yield Client(worker, release)
        finally:
            with contextlib.suppress(BrokenPipeError):
                worker.stdin.close()
            try:
                worker.wait(timeout=10)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait()
            worker.stdout.close()


def preflight(root):
    environments = {}
    for version in VERSIONS:
        with engine(root, version) as client:
            success = 0
            problems = []
            for key in data.TASKS:
                for seed in SMOKE:
                    _, _, _, valid = client.block(
                        [key], 65536 if seed == SMOKE[2] else 8192, seed, [0, 1]
                    )
                    for m, flags in enumerate(valid):
                        if not all(flags):
                            problems.append([key, seed, m])
                        else:
                            success += 1
            print(version, success, "passed", problems, flush=True)
            if problems:
                raise ValueError("Preflight failed")
            environments[version] = client.env
    return environments


if __name__ == "__main__":
    preflight(Path(sys.argv[1]))
