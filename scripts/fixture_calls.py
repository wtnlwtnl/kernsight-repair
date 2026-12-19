"""Pinned dispatch of a single pytest check in an empty working directory."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

import fixture_inputs as fi

CHILD = Path(__file__).resolve().with_name("fixture_child.py")
WORKLOADS = ("unittest", "xunit", "mixed")


def call(py, roots, panels, task, diagnose=False):
    era, role, mode, label, count, seed, suite = task
    code = roots[era][role].absolute()
    with tempfile.TemporaryDirectory() as folder:
        cwd = Path(folder) / "suite"
        cwd.mkdir()
        if mode == "module":
            if label not in fi.PANELS[suite]:
                raise ValueError("Unexpected panel")
            shutil.copytree(panels[suite] / "testing", cwd / "testing")
        report = cwd / "output.json"
        settings = {
            "HOME": folder,
            "TMPDIR": folder,
            "XDG_CACHE_HOME": folder,
            "PATH": str(py[era].parent) + os.pathsep + os.defpath,
            "LANG": "C.UTF-8",
            "PYTHONHASHSEED": str(seed),
            "PYTHONPATH": str(code),
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "FIXTURE_REPORT": str(report),
        }
        command = [
            str(py[era]),
            "-s",
            "-B",
            *([] if mode == "module" else ["-W", "ignore"]),
            str(CHILD),
            str(code),
            mode,
            label,
            str(count),
        ]
        with subprocess.Popen(
            command,
            env=settings,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            text=True,
            errors="replace",
        ) as proc:
            try:
                log, _ = proc.communicate(timeout=180 if mode == "module" else 90)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate()
                return {"failure": "timeout"}
            if diagnose:
                print("worker", task, proc.returncode, log[-1300:])
            if proc.returncode or not report.is_file():
                return {"failure": f"process {proc.returncode}"}
            return json.loads(report.read_text())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reports", type=Path, default=Path("results/reports"))
    p.add_argument("--envs", type=Path, default=Path("runs/report-env"))
    p.add_argument("--data", type=Path, default=Path("data/reports"))
    p.add_argument("--diagnose", action="store_true")
    args = p.parse_args()
    py = fi.interpreters(args.envs)
    with fi.materialize(args.data, args.reports) as (roots, panels, _):
        for name in WORKLOADS:
            expected = {}
            for era in ("early", "later"):
                for role in fi.CASES[era]:
                    if (era == "early" and role in ("focus", "rest")) or (
                        era == "early" and name != "unittest" and role != "previous"
                    ):
                        continue
                    task = (era, role, "preflight", name, 8, 9408232, era)
                    response = call(py, roots, panels, task, args.diagnose)
                    print(era, role, name, response)
                    if (
                        response.get("exit") != 0
                        or response["n"] != 24
                        or response["ran"]
                        or response["order"] != expected.setdefault(era, response["order"])
                    ):
                        raise RuntimeError("Failed collection preflight")


if __name__ == "__main__":
    main()
