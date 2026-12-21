import unittest

from promotion import features, rankings
from records import Obs


class PromotionTests(unittest.TestCase):
    def test_aggregate_and_raw_can_diverge_from_snapshot(self):
        d = {1: Obs(10000, 10010, False, 0.05), 2: Obs(9000, 8500, True, 0)}
        flags = features(d, "mixed")
        self.assertEqual(
            [flags[k] for k in ("aggregate", "availability", "overlap", "raw10", "raw20")],
            [1, 1, 0, 1, 0],
        )

    def test_original_path_breaks_ties_and_unknown_members_can_still_be_tested(self):
        f = Obs(1000, 1009, True, 0)
        stats = [features({1: f, 2: f}, "mixed"), features({}, ""), features({2: f}, "mixed")]
        a = rankings([1, 2, 0], stats)
        self.assertEqual(a["path"], [1, 2, 0])
        self.assertEqual(a["availability"], [2, 0, 1])
        self.assertEqual(a["overlap"], [0, 2, 1])
        self.assertEqual(a["any"], [2, 0, 1])
        self.assertEqual(a["raw50"], [0, 2, 1])
