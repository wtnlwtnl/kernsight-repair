import unittest

from concordance import pair_stats, summarize


class ConcordanceTests(unittest.TestCase):
    def test_one_winner_under_some_resolutions(self):
        # Two certain cells can both be assigned to a third member.
        r = pair_stats([0b001, 0b010, 0b100], [0b001, 0b010, 0b011])
        self.assertEqual((r["left_gain"], r["right_gain"]), (2, 0))
        self.assertEqual((r["joint"], r["disputed"]), (2, 3))
        self.assertEqual((r["joint_gain"], r["min_gain"], r["max_gain"]), (1, 0, 2))
        self.assertEqual(r["common_keys"], 2)

    def test_possible_winner_absent_from_intersection(self):
        r = pair_stats([1, 2, 1], [1, 2, 2])
        self.assertEqual((r["left_gain"], r["right_gain"], r["joint_gain"]), (1, 1, 1))
        self.assertEqual((r["min_gain"], r["max_gain"]), (0, 1))

    def test_different_best_members_robust(self):
        r = pair_stats([3, 4], [1, 12])
        self.assertEqual((r["min_gain"], r["max_gain"]), (1, 2))
        s = list(summarize([dict(mode="test", d=4, **r)]))[0]
        self.assertEqual((s["both_gain"], s["low"], s["high"]), (1, 0.25, 0.50))

    def test_wrong_dimensions(self):
        with self.assertRaises(ValueError):
            pair_stats([1], [1, 2])
