"""Measure elapsed time and maximum individual process RSS for a reproduction command (Linux)."""

from __future__ import annotations

import json
import os
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path

if __name__ == "__main__":
    if len(sys.argv) < 3 or platform.system() != "Linux":
        raise SystemExit(
            "Usage on Linux: python scripts/profile_run.py runs/cost.jsonl -m kernsight amtrace ..."
        )
    target = Path(sys.argv[1])
    target.parent.mkdir(exist_ok=True, parents=True)
    t0 = time.perf_counter()
    pr = subprocess.run([sys.executable, *sys.argv[2:]], check=False)
    elapsed = time.perf_counter() - t0
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    info = {
        "args": sys.argv[2:],
        "exit": pr.returncode,
        "peak_process_mib": usage.ru_maxrss / 1024,
        "wall_s": elapsed,
        "user_s": usage.ru_utime,
        "system_s": usage.ru_stime,
        "python": platform.python_version(),
        "system": platform.system(),
        "arch": platform.machine(),
        "env": {
            k: os.environ.get(k)
            for k in ["OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"]
        },
    }
    with target.open("a", encoding="utf8") as f:
        f.write(json.dumps(info) + "\n")
    print(info)
    raise SystemExit(pr.returncode)
