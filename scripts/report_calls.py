"""Isolate all timed and validation requests in fresh Python interpreters."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from report_data import SIDE, check_env, env, files, schedule, trees

WORKER = Path(__file__).resolve().with_name("report_worker.py")
LIMIT = {"panel": 60, "time": 300, "preflight": 300, "profile": 1200}


def invoke(python, data, roots, role, case, mode, seed, test="", diagnose=False):
    command = [
        str(python.absolute()),
        "-B",
        "-s",
        "-W",
        "ignore",
        str(WORKER),
        str(roots[role]),
        str(roots["installed"]),
        str(data.resolve()),
        case,
        mode,
        test,
    ]
    with tempfile.TemporaryDirectory() as folder:
        settings = {
            "HOME": folder,
            "PATH": os.defpath,
            "LANG": "C.UTF-8",
            "TMPDIR": folder,
            "PYTHONHASHSEED": str(seed),
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
        }
        try:
            result = subprocess.run(
                command,
                cwd=folder,
                env=settings,
                timeout=LIMIT[mode],
                check=False,
                capture_output=True,
                text=True,
                errors="replace",
            )
        except subprocess.TimeoutExpired:
            return {"failure": "timeout"}
    last = result.stdout.rstrip().split("\n")[-1]
    if result.returncode or not last.startswith("RESULT "):
        answer = {"failure": "interpreter"}
    else:
        answer = json.loads(last[len("RESULT ") :])
    if "failure" in answer and diagnose:
        print(result.stdout[-1100:], result.stderr[-1200:], file=sys.stderr, flush=True)
    if "frames" in answer:
        answer["frames"] = [v for v in answer["frames"] if v[0].endswith(".py")]
    return answer


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("data/reports"))
    p.add_argument("--envs", type=Path, default=Path("runs/report-env"))
    p.add_argument("--only", nargs="+")
    args = p.parse_args()
    check_env(args.envs)
    files(args.data)
    for c, seed in schedule():
        name = c["name"]
        if args.only and name not in args.only:
            continue
        py = env(args.envs, c["environment"])
        with trees(args.data, c) as roots:
            for role in SIDE:
                result = invoke(
                    py, args.data, roots, role, name, "preflight", seed % (1 << 32), diagnose=True
                )
                print(name, role, result, flush=True)


if __name__ == "__main__":
    main()
