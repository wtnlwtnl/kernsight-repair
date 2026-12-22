"""Boundary checks for the raw-count reader on deliberately small inputs."""

import unittest

from workload_audit import check_chain, check_drop, check_rank, states


class WorkloadAuditTests(unittest.TestCase):
    def test_asymmetric_boundary(self):
        a = states([501], [500], 20)
        self.assertTrue(a["passes"] and a["rise"])
        self.assertFalse(a["over"] or a["miss"])
        self.assertTrue(states([499], [500], 20)["drop"])
        self.assertFalse(states([500], [501], 20)["drop"])

    def test_median_and_range_can_disagree(self):
        c = {"parent": [490, 500, 510], "whole": [501, 502, 503], "replacement": [494, 499, 504]}
        row = dict(
            cell="10",
            cap_bp="20",
            label="replacement",
            previous="whole",
            mode="range",
            passes="0",
            miss_w="1",
            recovered="0",
            new_miss="0",
            definite_miss_w="0",
            definite_recovery="0",
            step_drop="0",
            step_possible="1",
            adverse="1",
            over_previous="1",
        )
        check_chain(row, c, 20)
        with self.assertRaises(ValueError):
            check_chain(row | dict(mode="median"), c, 20)
        check_chain(
            row
            | dict(
                mode="median",
                passes="1",
                recovered="1",
                step_drop="1",
                adverse="0",
                over_previous="0",
            ),
            c,
            20,
        )
        row.update(
            edit="R-010",
            relation="combined",
            miss="0",
            unresolved="1",
            rise="0",
            drop="0",
            neither="1",
            w_miss="0",
        )
        check_drop(row, c | {"chosen": c["replacement"]}, 20, {"D"})

    def test_rank_difference_uses_whole(self):
        # A one-count difference is exactly 0.2% of 500. Change the
        # denominator by one and the ordering no longer clears the margin.
        c = {
            "whole": [499, 500, 500],
            "drop-a": [451],
            "drop-b": [450],
            "drop-c": [454],
            "drop-d": [453],
        }
        row = dict(
            cell="1",
            mode="range",
            cap_bp="20",
            matched="B",
            beats_all="1",
            beaten="0",
            beats_a="1",
            a_better="0",
            drops="1",
            a_drops="1",
        )
        check_rank(row, c, 20, {"B"})
        with self.assertRaises(ValueError):
            check_rank(row, c | {"whole": [499, 500, 501]}, 20, {"B"})
        check_rank(row | dict(beats_a="0", beats_all="0"), c | {"whole": [499, 500, 501]}, 20, {"B"})

    def test_whole_is_its_own_reference(self):
        row = dict(
            cell="1",
            mode="range",
            cap_bp="20",
            label="whole",
            previous="parent",
            passes="0",
            miss_w="1",
            recovered="0",
            new_miss="0",
            definite_miss_w="0",
            definite_recovery="0",
            step_drop="0",
            step_possible="1",
            adverse="0",
            over_previous="1",
        )
        check_chain(row, {"whole": [498, 500, 502], "parent": [500]}, 20)
