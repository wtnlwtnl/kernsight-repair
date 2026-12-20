"""The Linux wrapper must reap only descendants and preserve the driver status."""

import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux child subreaper")
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sandbox_series.py"


def test_exit_status_and_reaping():
    source = """
import os
if os.fork():
    os.wait()
    raise SystemExit(7)
if os.fork():
    os._exit(0)
os._exit(0)
"""
    result = subprocess.run(
        [sys.executable, SCRIPT, "-c", source],
        check=False,
        timeout=20,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 7
    assert "Reaped 1 orphaned" in result.stderr


def test_normal_exit():
    result = subprocess.run(
        [sys.executable, SCRIPT, "-c", "print(5)"],
        timeout=20,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == "5"
    assert "Reaped 0 orphaned" in result.stderr
