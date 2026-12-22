import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from workload_cost import Trial, occupied, summarize, trials


class WorkloadCostTests(unittest.TestCase):
    def test_concurrent_studies(self):
        times = [(4, 8), (2, 4), (15, 24), (0, 4), (5, 7), (12, 12), (15, 24)]
        self.assertEqual(occupied(times), 17)
        self.assertEqual(occupied([]), 0)
        with self.assertRaises(ValueError):
            occupied([(1, 0)])

    def test_count_retained_repeats_but_deduplicate_files_and_intervals(self):
        a = Trial(3, 24, "p", 1, 2, 9, 100, (("abc", 20),))
        b = Trial(3, 24, "w", 4, 4, 10, 105, (("abc", 20), ("def", 15)))
        res = summarize("example", [a, b, a])
        self.assertEqual(res["profile_s"], 20)
        self.assertEqual(res["covered_s"], 8)
        self.assertEqual(res["distinct_ci_bytes"], 35)
        self.assertEqual(res["event_keys"], 1)
        self.assertEqual(res["instructions"], 305)
        with self.assertRaises(ValueError):
            summarize("example", [a, b, Trial(3, 24, "w", 1, 2, 9, 110, (("abc", 3),))])

    def test_native_preflight_rejection_has_no_count(self):
        start = "2026-12-22T03:21:00+00:00"
        task = dict(
            event=4,
            cell=7,
            label="pp",
            packages={"p": {"rustc": {"sha256": "test", "bytes": 13}}},
            status="accepted",
            runs=[
                dict(repeat=k, started=start, prepared=start, finished=start, instructions=100 + k)
                for k in (1, 2, 3)
            ],
        )
        failed = task | dict(label="pt", status="incompatible", runs=[])
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "pp.json").write_text(json.dumps(task))
            (folder / "pt.json").write_text(json.dumps(failed))
            totals = summarize("cross", list(trials(folder, None, 2)))
            self.assertEqual(totals["runs"], 3)
            self.assertEqual(totals["distinct_ci_bytes"], 13)
            failed["runs"] = task["runs"]
            (folder / "pt.json").write_text(json.dumps(failed))
            with self.assertRaises(ValueError):
                list(trials(folder, None, 2))
