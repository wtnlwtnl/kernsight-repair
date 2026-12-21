import csv
import json
import os
import re
import subprocess
import sys
import unittest

from quartets import CASES
from records import ARCHIVE, ROOT, rows


class FourCompilerStudies(unittest.TestCase):
    def test_source_anchors(self):
        versions = {
            (int(r["event"]), int(r["member"])): r["version"] for r in rows(ARCHIVE / "members.csv")
        }
        for n, r in CASES.items():
            with self.subTest(event=n):
                f = r.series
                resources = json.loads((f / "resources.json").read_bytes())
                data = json.loads((f / "trees.json").read_bytes())
                self.assertEqual(data["parent"], r.parent)
                self.assertEqual(data["bundle"], r.bundle)
                self.assertEqual(data["suite"], r.suite)
                self.assertEqual(len(data["changed"]), r.files)
                self.assertEqual(data["parent_digest"], data["variants"]["0000"]["content"])
                self.assertEqual(data["whole_digest"], data["variants"]["1111"]["content"])
                self.assertEqual(len({v["compiled"] for v in data["variants"].values()}), 16)
                for letter, i in zip("ABCD", r.members, strict=True):
                    self.assertEqual(
                        resources[letter + ".diff"]["url"].split("/")[-1], versions[n, i] + ".diff"
                    )
                for name, entry in resources.items():
                    self.assertTrue(re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]), name)
                for role, commit in [("src", r.bundle), ("base", r.parent), ("suite", r.suite)]:
                    self.assertTrue(resources[role + ".tgz"]["url"].endswith(commit))

    def test_schedule(self):
        for r in CASES.values():
            self.assertEqual(r.order[0], "1111")
            self.assertEqual(sorted(r.order), [f"{n:04b}" for n in range(16)])
            for a, b in zip(r.order, r.order[1:]):
                self.assertEqual(sum(x != y for x, y in zip(a, b)), 1)

    def test_doc_requirement(self):
        # The only witness requiring rustdoc belongs to #162859.
        for item in CASES.values():
            flags = {row["profile"] for row in rows(item.series / "menu.csv")}
            self.assertEqual(any(kind.startswith("doc") for kind in flags), item.main)
            if not item.main:
                self.assertEqual(flags, {"check", "debug"})

    def test_control_menus(self):
        for n, r in CASES.items():
            with (r.series / "menu.csv").open(encoding="utf8") as f:
                chosen = [int(row["cell"]) for row in csv.DictReader(f) if row["group"] != "protect"]
            self.assertEqual(chosen, list(r.keys))
            # No cross-case global state. Load each scorer in its own interpreter.
            p = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "from powerset_results import *\n"
                        "from decisions import Cost\n"
                        "d={k:Cost(1,1,1) for k in META}\n"
                        "sub=Menu({v:d for v in STATES.values()},'0000',STATES,ADDITIONS)\n"
                        "results=analyze(sub,d,[],[])\n"
                        "print(STUDY.event,len(results['pairs']),len(results['prediction']))"
                    ),
                ],
                cwd=ROOT,
                capture_output=True,
                check=True,
                text=True,
                env=dict(os.environ, KSR_ROLLUP=str(n), PYTHONPATH="src"),
            )
            event, n_pairs, n_totals = map(int, p.stdout.split())
            self.assertEqual(event, n)
            self.assertEqual(n_pairs, 32 * (len(chosen) + (4 if r.main else 0)))
            self.assertEqual(n_totals, {162859: 24, 164224: 12, 166613: 6}[n])
