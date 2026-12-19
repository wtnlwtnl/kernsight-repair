"""Local process adapter. No project or driver code runs during offline verification."""

from __future__ import annotations

import hashlib
import json
import os
import select
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import django_data as d

WORKER = Path(__file__).resolve().with_name("django_worker.py")


def environment(env):
    exe = env.absolute() / "bin/python"
    if not exe.is_file() or not (env / "pyvenv.cfg").is_file():
        raise ValueError("Specify a dedicated Django environment")
    code = """import importlib.metadata as m,sys,json
print(json.dumps([sys.version.split()[0], {k:m.version(k) for k in sys.argv[1:]}]))"""
    expect = dict(line.split("==") for line in d.LOCK.read_text().splitlines() if line)
    py, deps = json.loads(subprocess.check_output([exe, "-IsB", "-c", code, *expect]))
    if deps != expect or not py.startswith("3.12."):
        raise ValueError("Recreate the pinned Python 3.12 benchmark environment")
    return exe, {"python": py, "dependencies": deps}


@contextmanager
def workspace(folder, pair):
    with TemporaryDirectory() as tmp:
        roots = {}
        details = {}
        for side, sha in zip(("old", "new"), pair, strict=True):
            roots[side] = Path(tmp) / side
            details[side] = d.unpack(folder, roots[side], sha)
        yield roots, details


class Backend:
    def __init__(self, exe, framework, bench, *, seed):
        self.cmd = [str(exe), "-B", "-P", "-s", "-u", str(WORKER), str(framework), str(bench)]
        self.env = {
            "LC_ALL": "C.UTF-8",
            "TZ": "UTC",
            "PATH": str(exe.parent) + os.pathsep + os.defpath,
            "PYTHONHASHSEED": str(seed),
            "PYTHONNOUSERSITE": "1",
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
        }
        self.process = None
        self.cwd = framework

    def __enter__(self):
        self.process = subprocess.Popen(
            self.cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            env=self.env,
            cwd=self.cwd,
            text=True,
        )
        try:
            self.info = self.read()
        except BaseException:
            self.close()
            raise
        return self

    def read(self):
        if not select.select([self.process.stdout], [], [], 120)[0]:
            raise TimeoutError("Django benchmark command timed out")
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("Django worker exited prematurely")
        return json.loads(line)

    def ask(self, op, arg):
        self.process.stdin.write(json.dumps([op, arg]) + "\n")
        self.process.stdin.flush()
        result = self.read()
        if "error" in result:
            return {"error": result["error"]}
        return result["ok"]

    def close(self):
        if self.process:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process.stdout.close()
            self.process = None

    def __exit__(self, kind, *args):
        self.close()


def panel(exe, roots, suite, seed, *, preflight=False):
    metadata, answers = {}, {}
    for side in ("old", "new"):
        with Backend(exe, roots[side], suite, seed=seed) as backend:
            metadata[side] = backend.info
            probes = {}
            for name in d.METHODS:
                observed = backend.ask("probe", name)
                if preflight and (type(observed) is dict or observed[0] != observed[1]):
                    print("Incompatible", side, name, flush=True)
                probes[name] = observed
            answers[side] = probes
    return {"workers": metadata, "outputs": answers}


def preflight(folder, env):
    exe, dependencies = environment(env)
    d.prepare(folder)
    jumps = d.observations(folder)
    print("Jumps", len(jumps), "Environment", dependencies, flush=True)
    with TemporaryDirectory() as bench:
        code = d.unpack(folder, Path(bench))
        print("Benchmark package", code, flush=True)
        for high, pair in sorted(d.PAIRS.items()):
            with workspace(folder, pair) as (roots, _details):
                row = panel(exe, roots, bench, 4913, preflight=True)
                # Report environmental incompatibilities, not cross-version differences.
                print("Preflight", high, row["workers"], flush=True)


def signature(files):
    h = hashlib.sha256()
    for path in (WORKER, __file__, d.__file__, d.LOCK, d.DESIGN, *files):
        h.update(Path(path).read_bytes())
    return h.hexdigest()
