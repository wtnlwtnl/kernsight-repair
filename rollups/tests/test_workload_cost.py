import unittest

from workload_cost import Trial, occupied, summarize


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
