import unittest

from earlier import extra, prioritize, scores


class EarlierReportTests(unittest.TestCase):
    def test_first_tie_does_not_guarantee_full_tie_set(self):
        hits = [1, 2, 0]
        self.assertEqual(extra(2, hits, [0, 1]), (1, 0))
        self.assertEqual(extra(3, hits, [0, 1]), (1, 1))
        self.assertEqual(extra(0, hits, [0, 1]), (0, 0))

    def test_greedy_sees_only_current_response(self):
        indices = []

        def ask(i):
            indices.append(i)
            return [1, 3, 4][i]

        replay = prioritize([0, 1, 2], [7, 7, 7], [1, 3, 4], ask, "greedy")
        self.assertEqual(indices, [])
        self.assertEqual(next(replay), (1, 2))
        self.assertEqual(indices, [1])
        self.assertEqual(next(replay), (2, 3))
        self.assertEqual(indices, [1, 2])
        self.assertEqual(next(replay), (0, 3))
        fixed = list(prioritize([0, 1, 2], [7, 7, 7], [1, 3, 4], ask, "overlap"))
        self.assertEqual(fixed, [(1, 2), (0, 2), (2, 3)])

    def test_missing_does_not_displace_a_known_zero_on_ties(self):
        for mode in ("path", "overlap", "greedy"):
            self.assertEqual(
                next(prioritize([2, 1, 0], [7, 0, 0], [0, 0, 0], lambda i: 0, mode)), (2, 0)
            )
        self.assertEqual(
            next(prioritize([2, 1, 0], [7, 0, 0], [0, 0, 0], lambda i: 0, "availability")), (0, 0)
        )

    def test_equal_rollup_weight(self):
        panels = [dict(event=1, probes=1), dict(event=2, probes=0)]
        records = [
            dict(
                event=i,
                order=order,
                rule=rule,
                matched=1 if order == "overlap" else 0,
                d=d,
                queries=1,
                missed=1,
            )
            for i, d in [(1, 2), (2, 100)]
            for rule in ("first", "1", "2", "3", "5", "all")
            for order in ("path", "availability", "overlap", "greedy")
        ]
        result = next(
            r for r in scores(panels, records) if r["order"] == "overlap" and r["scope"] == "all"
        )
        self.assertAlmostEqual(result["path_delta"], 0.255)
