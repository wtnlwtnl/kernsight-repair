"""Smallest examples separating publication, edit and revision eligibility."""

import unittest

from chronology import additions, visible


class Visibility(unittest.TestCase):
    def test_strict_before(self):
        end = "2026-12-19T01:01:01Z"
        base = dict(
            created="2026-12-19T00:00:00Z",
            updated="2026-12-19T01:01:00Z",
            edited="",
            present="1",
            bot="1",
            same_created="1",
            same_body="1",
        )
        self.assertTrue(visible(base, end))
        self.assertFalse(visible(dict(base, updated=end), end))
        self.assertFalse(visible(dict(base, edited=end), end))
        self.assertFalse(visible(dict(base, same_body="0"), end))
        self.assertFalse(visible(dict(base, bot="0"), end))
        self.assertFalse(visible(dict(base, present="0"), end))

    def test_no_fallback_to_older_positive(self):
        a = dict(
            selected=0, created="2026-12-13", comment=1, visible=1, directive="never", label="mixed"
        )
        b = dict(
            selected=1,
            created="2026-12-14",
            comment=2,
            visible=0,
            directive="iffy",
            label="improvement",
        )
        example = additions([a, b], 3)
        self.assertEqual(
            (
                example["timed"],
                example["eligible_mode"],
                example["ever_warned"],
                example["latest_heading"],
            ),
            (0, 1, 1, 0),
        )
        self.assertEqual(additions([a, dict(b, visible=1)], 3)["timed"], 3)
        self.assertEqual(additions([a], 0)["eligible_warning"], 0)
        self.assertEqual(additions([], 0)["ever_warned"], 0)
