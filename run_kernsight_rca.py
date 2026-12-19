#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> int:
    if sys.argv[1:2] == ["--research"]:
        from kernsight.cli import main as research_main
        research_main(sys.argv[2:])
        return 0

    agent_root = Path(__file__).resolve().parent
    runtime_root = agent_root / "runtime"
    entrypoint = runtime_root / "models" / "kernsight_rca" / "run_kernsight_rca.py"
    command = [sys.executable, str(entrypoint), *sys.argv[1:]]
    completed = subprocess.run(command, cwd=runtime_root)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
