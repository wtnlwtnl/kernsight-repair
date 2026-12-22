"""The self-contained, controlled cross-host check must agree with the offline tables."""

import subprocess
import sys
import unittest

from records import ROOT


class HostCheck(unittest.TestCase):
    def test_controlled(self):
        # Test without PYTHONPATH, installed packages or any network access.
        command = [sys.executable, "-I", "-S", str(ROOT / "replication/check_host.py")]
        text = subprocess.check_output(command + ["--five"], text=True, cwd=ROOT / "tests")
        lines = [r for r in text.splitlines() if r.startswith("#")]
        self.assertEqual(len(lines), 10)
        self.assertTrue(all("recorded" in r for r in lines))
        self.assertTrue(
            any(
                "#162907 recorded median  B/A +19.9988" in r and "first three pass False" in r
                for r in lines
            )
        )
        self.assertTrue(
            any("#165760 recorded range" in r and "all four pass True" in r for r in lines)
        )

    def test_replay(self):
        folder = ROOT / "replication/controlled"
        cmd = [
            sys.executable,
            "-I",
            "-S",
            str(ROOT / "replication/check_host.py"),
            "--read",
            str(folder),
        ]
        text = subprocess.check_output(cmd, text=True)
        lines = [r for r in text.splitlines() if r.startswith("#")]
        self.assertEqual(len(lines), 4)
        self.assertEqual([r.replace("recorded", "comparison") for r in lines[:2]], lines[2:])
