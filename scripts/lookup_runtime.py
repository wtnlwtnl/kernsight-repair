"""Materialize the measured pytest overlays and local repairs without editing any checkout."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

import fixture_inputs as fi
import report_data as rd

CASE = next(c for c in rd.config()["cases"] if c["name"] == "paths")
FOCUS = "_pytest/config/__init__.py"
FORWARD = ("installed", "D", "F", "DF")
ALL = (*FORWARD, "previous", "focus", "rest", "owned")
LAYOUTS = ("nested", "empty", "spread")
PANEL = tuple(
    f"testing/test_{module}.py"
    for module in ("config", "conftest", "pluginmanager", "collection", "pathlib", "findpaths")
)
CHILD = Path(__file__).resolve().with_name("lookup_child.py")


def sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def edit(text, version):
    def change(before, after):
        nonlocal text
        if text.count(before) != 1:
            raise ValueError(f"Missing unique patch site for {version}")
        text = text.replace(before, after)

    if version not in ("D", "F", "DF", "owned"):
        raise ValueError("Unexpected backport")
    init = "        self._noconftest = False\n"
    if "D" in version:
        start = "        # XXX these days we may rather want to use config.rootpath"
        change(
            start,
            "        loaded = self._dirpath2confmods.get(directory)\n"
            "        if loaded is not None:\n"
            "            return loaded\n\n" + start,
        )
    if "F" in version:
        check = (
            "        if path.is_file():\n"
            "            directory = path.parent\n"
            "        else:\n"
            "            directory = path\n"
        )
        change(check, "        directory = self._containing_folder(path)\n")
        change(
            init,
            init + "\n        @lru_cache(maxsize=256)\n"
            "        def folder(item: Path) -> Path:\n"
            "            return item.parent if item.is_file() else item\n\n"
            "        self._containing_folder = folder\n",
        )
    if version == "owned":
        change(
            init,
            init
            + "        self._getconftestmodules = lru_cache(maxsize=128)(self._getconftestmodules)\n",
        )
    compile(text, FOCUS, "exec")
    return text


@contextmanager
def builds(data, reports):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        live = root / "installed"
        code = {}
        for role in rd.SIDE:
            ref = CASE[role]
            file = data / f"{ref}.tar.gz"
            if rd.digest(file.read_bytes()) != CASE[role + "_sha256"]:
                raise ValueError("Checkout hash mismatch")
            fi.snapshot(file, ref, root / role)
            code[role] = root / role / "src"
        with gzip.open(reports / "paths.json.gz", "rt") as f:
            record = json.load(f)
        info = rd.inventory(code, CASE)
        if info != record["sources"]:
            raise ValueError("Unexpected product or test edits")
        for role in ("focus", "rest"):
            code[role] = root / role
        profiles = {
            v["request"][0]: v["answer"] for v in record["calls"] if v["request"][1] == "profile"
        }
        hit = rd.locate(info, profiles)
        if not hit or hit["path"] != FOCUS or rd.split(code, info, hit) != record["pair"]:
            raise ValueError("Cannot reconstruct original rollback")
        for name in ("D", "F", "DF", "owned"):
            code[name] = root / name
            shutil.copytree(code["installed"], code[name], copy_function=os.link)
            file = code[name] / FOCUS
            fi.place(file, edit(file.read_text(), name).encode())
        hashes = {}
        for name, path in code.items():
            with (path / "_pytest/_version.py").open("x") as f:
                f.write(
                    "version = __version__ = '7.0.0'\nversion_tuple = __version_tuple__ = (7, 0, 0)\n"
                )
            hashes[name] = sha(fi.tree_map(path))
        if len(set(hashes.values())) != len(ALL):
            raise ValueError("Duplicate variants")
        if any(not (live / item).is_file() for item in PANEL):
            raise ValueError("Missing tests")
        yield code, live, {"builds": hashes, "tests": sha(fi.tree_map(live / "testing"))}


def environment(envs):
    python = rd.env(envs, CASE["environment"]).absolute()
    lock = rd.ROOT / "manifests/report-env/modern.txt"
    expected = dict(s.split("==") for s in lock.read_text().splitlines() if s)
    snippet = """
import importlib.metadata as md,json,sys,platform
print(json.dumps([platform.python_version(),{k:md.version(k) for k in sys.argv[1:]}]))
"""
    actual = json.loads(subprocess.check_output([python, "-I", "-c", snippet, *expected]))
    if actual != [rd.config()["python"]["modern"], expected]:
        raise ValueError("Expected the pinned modern environment")
    return python, actual


def call(python, code, root, role, mode, label, seed, diagnose=False):
    with tempfile.TemporaryDirectory() as folder:
        cwd = Path(folder) / "suite"
        cwd.mkdir()
        if mode == "suite":
            shutil.copytree(root / "testing", cwd / "testing")
            label = json.dumps(PANEL)
        output = cwd / "result.json"
        settings = {
            "HOME": folder,
            "XDG_CACHE_HOME": folder,
            "TMPDIR": folder,
            "LANG": "C.UTF-8",
            "PYTHONHASHSEED": str(seed),
            "PYTHONPATH": str(code[role].absolute()),
            "PATH": str(python.parent) + os.pathsep + os.defpath,
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "LOOKUP_REPORT": str(output),
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
        }
        cmd = [str(python), "-B", "-s", str(CHILD), str(code[role]), mode, label]
        with subprocess.Popen(
            cmd,
            cwd=cwd,
            env=settings,
            start_new_session=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        ) as proc:
            try:
                text, _ = proc.communicate(timeout=180)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                return {"failure": "timeout"}
        if diagnose:
            print(text[-2300:])
        if proc.returncode or not output.is_file():
            return {"failure": f"exit {proc.returncode}"}
        return json.loads(output.read_text())


def arguments(cli):
    cli.add_argument("--data", type=Path, default=Path("data/reports"))
    cli.add_argument("--reports", type=Path, default=Path("results/reports"))
    cli.add_argument("--envs", type=Path, default=Path("runs/report-env"))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    arguments(cli)
    cli.add_argument("--panel", action="store_true")
    args = cli.parse_args()
    py, _ = environment(args.envs)
    with builds(args.data, args.reports) as (code, source, signature):
        print(signature)
        if args.panel:
            obs = call(py, code, source, "installed", "suite", "", 0, True)
            print(
                obs.get("failure"),
                obs.get("exit"),
                len(obs.get("collected", ())),
                obs.get("errors"),
            )
            if not obs.get("collected") or obs["errors"]:
                raise ValueError("Review installed collection")
            return
        for layout in LAYOUTS:
            ids = set()
            for role in ALL:
                r = call(py, code, source, role, "preflight", layout, 0)
                if not r.get("correct") or r["ns"] is not None:
                    raise ValueError((layout, role, r))
                ids.add(r["order"])
            print(layout, ids, flush=True)
            if len(ids) != 1:
                raise ValueError("Different test identities or collection order")


if __name__ == "__main__":
    main()
