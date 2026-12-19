"""Fetch immutable published release data and prepare temporary private snapshots."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import random
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

import requests

HERE = Path(__file__).resolve().parent
DATA_URL = "https://huggingface.co/datasets/SWE-Perf/SWE-Perf/resolve/6298f128c550e92ac25af17653cf092224046516/data/test-00000-of-00001.parquet"
REPO = "https://codeload.github.com/sympy/sympy/tar.gz/"
SEED = 650103


def manifest():
    return json.loads((HERE.parent / "manifests/swe.json").read_text())


def obtain(path, url, digest, fetch):
    if not path.is_file() and fetch:
        r = requests.get(url, timeout=120)
        r.raise_for_status()
        if hashlib.sha256(r.content).hexdigest() != digest:
            raise ValueError(f"Unexpected download for {path.name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(r.content)
    if not path.is_file():
        raise FileNotFoundError(f"Use --fetch to retrieve {path.name}")
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Source hash differs from the frozen revision {path.name}")
    return path


def archive(data, sha, fetch):
    return obtain(data / (sha + ".tar.gz"), REPO + sha, manifest()["archives"][sha], fetch)


def extract(src, sha, dst):
    with tarfile.open(src, "r|gz") as tf:
        for member in tf:
            if not member.isfile():
                continue
            parts = PurePosixPath(member.name).parts
            if len(parts) < 3 or parts[:2] != ("sympy-" + sha, "sympy"):
                continue
            out = dst.joinpath(*parts[1:])
            if ".." in parts or not out.resolve().is_relative_to(dst.resolve()):
                raise ValueError("Invalid member path")
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("xb") as f:
                f.write(tf.extractfile(member).read())
    if not (dst / "sympy/__init__.py").is_file():
        raise ValueError("Incomplete checkout")


def files(snapshot):
    return {
        p.relative_to(snapshot).as_posix(): p
        for p in (snapshot / "sympy").rglob("*.py")
        if not {"tests", "benchmarks"}.intersection(p.relative_to(snapshot).parts)
    }


def churn(old, new):
    a, b = files(old), files(new)
    delta = {}
    for k in sorted(a.keys() | b.keys()):
        x, y = (v[k].read_bytes() if k in v else b"" for v in (a, b))
        if x == y:
            continue
        lines = difflib.diff_bytes(
            difflib.unified_diff, x.splitlines(keepends=True), y.splitlines(keepends=True), n=0
        )
        delta[k] = sum(i[:1] in (b"+", b"-") for j, i in enumerate(lines) if j >= 2)
    return delta


class TrialError(RuntimeError):
    def __init__(self, mode, role, kind):
        super().__init__(f"{mode}/{role}/{kind}")
        self.data = {"mode": mode, "role": role, "kind": kind}


def invoke(roots, test, role, seed, mode="time"):
    env = {
        "PATH": os.defpath,
        "LANG": "C.UTF-8",
        "HOME": str(roots["base"].parent),
        "OPENBLAS_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "PYTHONHASHSEED": str(seed),
    }
    cmd = [
        sys.executable,
        "-B",
        "-s",
        "-P",
        "-W",
        "ignore",
        str(HERE / "package_worker.py"),
        str(roots[role]),
        str(roots["base"]),
        test,
        mode,
    ]
    try:
        r = subprocess.run(
            cmd,
            cwd=roots[role].parent,
            env=env,
            timeout=120,
            text=True,
            errors="replace",
            capture_output=True,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise TrialError(mode, role, "timeout") from exc
    if r.returncode:
        last = (r.stderr.strip().splitlines() or [f"exit-{r.returncode}"])[-1]
        print(role, mode, last[:150], file=sys.stderr, flush=True)
        raise TrialError(mode, role, last.split(":")[0][:80])
    result = r.stdout.splitlines()[-1]
    if not result.startswith("RESULT "):
        raise TrialError(mode, role, "invalid_result")
    return json.loads(result[7:])


@contextmanager
def snapshots(data, case) -> Iterator[dict[str, Path]]:
    with tempfile.TemporaryDirectory(prefix="releases-", dir=data) as directory:
        work = Path(directory).resolve()
        roots = {tag: work / tag for tag in ("head", "base", "narrow")}
        for role in ("head", "base"):
            sha = case[role]
            extract(archive(data, sha, False), sha, roots[role])
        yield roots


def designs():
    rng = random.Random(SEED)
    cases = manifest()["cases"]
    rng.shuffle(cases)
    return [(c, rng.getrandbits(52)) for c in cases]


def inspect(data, fetch=False, preflight=False):
    obtain(data / "swe.parquet", DATA_URL, manifest()["dataset"], fetch)
    for case, seed in designs():
        for role in ("head", "base"):
            archive(data, case[role], fetch)
        if preflight:
            with snapshots(data, case) as roots:
                print("Smoke", case["id"], flush=True)
                for role in ("head", "base"):
                    try:
                        invoke(roots, case["test"], role, seed % 2**32, "check")
                    except TrialError as e:
                        print(case["id"], e, flush=True)
    print("Checked 40 release archives and one published dataset")
