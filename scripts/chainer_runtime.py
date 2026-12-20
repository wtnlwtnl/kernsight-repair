"""Materialize pinned source files, then run pytest under bubblewrap on Linux."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

import fixture_inputs as fi
import index_trial as it
from package_data import obtain

HERE = Path(__file__).resolve().parent
LOCK = HERE.parent / "manifests/chainer-env.txt"
WORKER = HERE / "chainer_child.py"
URL = "https://codeload.github.com/chainer/chainer/tar.gz/refs/tags/v5.2.0"
SHA256 = "6ff05b30931019164ef15def6cd53e7982a7daee3d980fa454cab89663e4bfa5"
FULL = "tests/chainer_tests"
OPTIONS = [FULL, FULL + "/functions_tests", FULL + "/functions_tests/math_tests"]
VERSIONS = ("previous", 0, 1, 2, 3)
LIMIT = 450


def cli_options(cli):
    cli.add_argument("--env", type=Path, default=Path("../chainer-env"))
    cli.add_argument("--archive", type=Path, default=Path("../data/chainer/v5.2.0.tar.gz"))
    cli.add_argument("--data", type=Path, default=Path("../data/reports"))
    cli.add_argument("--reports", type=Path, default=Path("results/reports"))
    cli.add_argument("--out", type=Path, default=Path("runs/chainer"))


def source(file, dest):
    with tarfile.open(file, "r|gz") as tar:
        for member in tar:
            if not member.isfile():
                continue
            parts = PurePosixPath(member.name).parts
            if (
                not parts
                or parts[0] != "chainer-5.2.0"
                or ".." in parts
                or "\\" in member.name
                or member.size > 16 << 20
            ):
                raise ValueError("Unexpected archive member")
            if len(parts) < 2 or parts[1] not in ("tests", "chainer", "setup.cfg"):
                continue
            target = dest.joinpath(*parts[1:])
            target.parent.mkdir(exist_ok=True, parents=True)
            with target.open("xb") as copy:
                shutil.copyfileobj(tar.extractfile(member), copy)


def digest(file):
    return hashlib.sha256(file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def child_env(root):
    command = """import importlib.metadata as m, sys, json, platform
print(json.dumps([sys.base_prefix, platform.python_version(),
                  {d.metadata["Name"].lower():d.version for d in m.distributions()}]))"""
    reply = subprocess.check_output(
        [str(root / "bin/python"), "-I", "-B", "-c", command], text=True
    )
    base, version, deps = json.loads(reply)
    pinned = dict(v.split("==") for v in LOCK.read_text().splitlines() if v)
    if version != "3.9.25" or deps != pinned or "pytest" in deps:
        raise ValueError("Create a separate CPython 3.9.25 environment per chainer-env.txt")
    if not Path(base).is_absolute() or base == "/" or platform.system() != "Linux":
        raise ValueError("Expected a local Linux CPython environment")
    return base


@contextmanager
def unpack(args):
    obtain(args.archive, URL, SHA256, False)
    base = child_env(args.env)
    with (
        tempfile.TemporaryDirectory() as temp,
        it.materialize(args.data, args.reports) as (roots, _, sig),
    ):
        suite = Path(temp) / "suite"
        source(args.archive, suite)
        with gzip.open(HERE.parent / "results/index/observations.json.gz", "rt") as raw:
            saved = json.load(raw)
        if sig["early"] != saved["signature"]["early"]:
            raise ValueError("Different trial overlays")
        machine = {
            "parent_python": platform.python_version(),
            "interpreter": hashlib.sha256((args.env / "bin/python").read_bytes()).hexdigest(),
            "bwrap": subprocess.check_output(["bwrap", "--version"], text=True).strip(),
            "affinity": sorted(os.sched_getaffinity(0)),
            "arch": platform.machine(),
            "archive": SHA256,
            "overlays": sig["early"],
            "sources": {f.name: digest(f) for f in (Path(__file__), WORKER, LOCK)},
            "index": it.version(),
        }
        yield Runner(args.env.resolve(), base, suite, roots["early"]), machine


class Runner:
    def __init__(self, env, base, suite, builds):
        self.env, self.base, self.suite, self.builds = env, base, suite, builds

    def command(self, arm, part):
        if arm not in VERSIONS or part not in OPTIONS:
            raise ValueError("Unknown program or suite")
        args = [
            "bwrap",
            "--unshare-all",
            "--die-with-parent",
            "--new-session",
            "--dev",
            "/dev",
            "--proc",
            "/proc",
            "--tmpfs",
            "/tmp",
        ]
        for name in ["/usr", "/lib", "/lib64", self.base]:
            if not Path(name).exists() or (name == self.base and name.startswith("/usr/")):
                continue
            args += ["--ro-bind", name, name]
        for source, mount in (
            (self.env, "/runtime"),
            (self.suite, "/suite"),
            (self.builds[arm], "/framework"),
            (WORKER, "/probe.py"),
        ):
            args += ["--ro-bind", str(source.absolute()), mount]
        return args + [
            "--chdir",
            "/suite",
            "--",
            "/runtime/bin/python",
            "-B",
            "-s",
            "/probe.py",
            part,
        ]

    def launch(self, arm, part, token, timeout=None):
        env = {
            "PATH": os.defpath,
            "HOME": "/tmp",
            "TMPDIR": "/tmp",
            "LANG": "C.UTF-8",
            "SETUPTOOLS_USE_DISTUTILS": "stdlib",
            "PYTHONHASHSEED": str(token),
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
        }
        start = time.perf_counter_ns()
        with tempfile.TemporaryFile() as log:
            try:
                rc = subprocess.run(
                    self.command(arm, part),
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=timeout,
                    check=False,
                ).returncode
            except subprocess.TimeoutExpired:
                if timeout != LIMIT:
                    raise
                return {"timeout": True, "elapsed": time.perf_counter_ns() - start}
            elapsed = time.perf_counter_ns() - start
            offset = log.tell()
            log.seek(max(0, offset - 16384))
            tail = log.read().decode(errors="replace")
        lines = [s for s in tail.splitlines() if s.startswith("CHECKED-SETUP ")]
        if rc or len(lines) != 1:
            print(tail[-1700:], file=sys.stderr)
            raise RuntimeError("Worker terminated without a validation record")
        value = json.loads(lines[0].split(" ", 1)[1])
        if not value["valid"]:
            print(tail.split("CHECKED-SETUP ")[0][-2300:], file=sys.stderr)
        return {**value, "elapsed": elapsed}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli_options(cli)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    if args.fetch:
        obtain(args.archive, URL, SHA256, True)
        fi.fetch(args.data, True)
    with unpack(args) as (runner, machine):
        for part in OPTIONS:
            for arm in ("previous", 0):
                print("Checking", part, arm, flush=True)
                value = runner.launch(arm, part, 4008249478, timeout=LIMIT)
                print(value, flush=True)
                with (args.out / "checks.jsonl").open("a") as dest:
                    dest.write(json.dumps({"part": part, "arm": arm, "result": value}) + "\n")
                if value.get("timeout"):
                    break
                if not value["valid"]:
                    raise RuntimeError("Resolve installation or collection failures first")
            else:
                entry = {"machine": machine, "part": part}
                (args.out / "ready.json").write_text(json.dumps(entry) + "\n")
                return
    raise ValueError("No affordable scope")


if __name__ == "__main__":
    main()
