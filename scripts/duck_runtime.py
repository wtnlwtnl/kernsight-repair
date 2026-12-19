"""Launch separately pinned, in-memory engines. No client-supplied SQL is accepted."""

from __future__ import annotations

import contextlib
import json
import os
import select
import subprocess
import sys
import tempfile
from pathlib import Path

from kernsight import queries as q

HERE = Path(__file__).resolve().parent
RELEASES = json.loads((HERE.parent / "manifests/duck.json").read_text())
ALL = tuple(RELEASES["versions"])
SEEDS = (307, 9731, 20863, -1, -2, -3, -4)


def receive(worker):
    if not select.select([worker.stdout], [], [], 90)[0]:
        raise TimeoutError("Query process exceeded its response timeout")
    response = worker.stdout.readline()
    if not response:
        raise RuntimeError(f"Engine stopped, status {worker.poll()}")
    return json.loads(response)


class Engine:
    def __init__(self, worker, version):
        self.worker = worker
        self.env = receive(worker)
        cfg = self.env["settings"]
        if (
            self.env["version"][0] != "v" + version
            or cfg["threads"] != "1"
            or cfg["enable_external_access"].lower() != "false"
        ):
            raise ValueError("Unexpected version or engine settings")

    def execute(self, keys, mask, token, timed):
        self.worker.stdin.write(json.dumps([keys, mask, token, timed]) + "\n")
        self.worker.stdin.flush()
        times, rows = receive(self.worker)
        if (
            len(times) != len(keys)
            or len(rows) != len(keys)
            or any(type(t) is not int or (t > 0) != timed for t in times)
        ):
            raise ValueError("Unexpected timing or result length")
        return tuple(times), tuple(tuple(tuple(record) for record in values) for values in rows)


@contextlib.contextmanager
def engine(root, version):
    if version not in ALL or not sys.platform.startswith("linux"):
        raise ValueError("Expected a pinned Linux environment")
    command = [
        str((root / version / "bin/python").absolute()),
        "-I",
        "-B",
        str(HERE / "duck_worker.py"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        worker = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            cwd=tmp,
            env={**os.environ, "HOME": tmp, "XDG_CACHE_HOME": tmp, "TMPDIR": tmp},
        )
        try:
            yield Engine(worker, version)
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
    metadata = {}
    for version in ALL:
        with engine(root, version) as service:
            metadata[version] = service.env
            print(version, service.env, flush=True)
            for key in q.TAGS:
                for token in SEEDS:
                    reference = (q.oracle(key, token),)
                    for mask in (0, 1):
                        _, r = service.execute((key,), mask, token, False)
                        if reference != r:
                            raise ValueError((key, token, mask, "expected", reference, "actual", r))
                print("validated", key, len(SEEDS) * 2, flush=True)
    return metadata


if __name__ == "__main__":
    preflight(Path(sys.argv[1]))
