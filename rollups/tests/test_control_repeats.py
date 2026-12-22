import unittest

from control_repeats import clears, schedule, summary


class ControlRepeatTest(unittest.TestCase):
    def test_fixed_schedule_and_shared_versions(self):
        rows = [
            dict(event="42", cell=4, member=i, sha_p="p", sha_w="w", sha_t=str(i)) for i in [7, 3]
        ]
        order = list(schedule(rows))
        self.assertEqual(
            [(k, pos) for _, k, pos in order], [(k, pos) for _, k, pos in schedule(rows[::-1])]
        )
        self.assertEqual(
            {(k, d["sha_" + k]) for d, k, _ in order},
            {("w", "w"), ("p", "p"), ("t3", "3"), ("t7", "7")},
        )
        self.assertEqual([pos for _, _, pos in order], [1, 2, 3, 4])
        with self.assertRaises(ValueError):
            list(schedule([rows[0], rows[1] | dict(cell=5)]))

    def test_margin_and_event_weight(self):
        self.assertFalse(clears(500, 500, 0))
        self.assertTrue(clears(501, 500, 20))
        self.assertFalse(clears(502, 501, 20))
        first = dict(
            mode="range", bp=20, event=4, benchmark="include-blob", both=1, in_both=1, w_up=1, t_up=1
        )
        second = first | dict(benchmark="probe", both=0, in_both=0, t_up=0, event=5)
        a, b = summary([first, first, second])
        self.assertEqual((a["members"], a["events"], a["events_both"], a["both"]), (3, 2, 1, 2))
        self.assertEqual((a["in_both"], b["in_both"]), (2, 0))
        self.assertEqual((b["members"], b["events"], b["events_both"]), (1, 1, 0))
