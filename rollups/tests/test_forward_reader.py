"""The strict time interval and the decision procedure are independent of availability."""

import unittest

from forward_reader import END, FIRST, RETRIEVE, TERMS, frame, verify


def entry(n, when):
    return dict(event=n, merged=when, size=2)


def projection():
    searches = [dict(term=t, items=[], fetched=RETRIEVE, sha256="a" * 64) for t, _ in TERMS]
    return dict(day="2026-12-22", searches=searches, events=[])


class FutureFrameTests(unittest.TestCase):
    def test_empty_is_a_result(self):
        self.assertEqual(verify(projection()), [])

    def test_intersection_is_wrong(self):
        d = projection()
        a, b = d["searches"]
        a["items"] = [entry(1, FIRST), entry(2, END)]
        b["items"] = [
            entry(2, END),
            entry(3, "2026-12-22T10:59:59Z"),
            entry(4, "2026-12-22T00:29:59Z"),
        ]
        self.assertEqual([r["event"] for r in frame([a, b])], [1, 3])
        with self.assertRaisesRegex(ValueError, "omitted"):
            verify(d)
        a["items"].append(entry(3, END))
        with self.assertRaisesRegex(ValueError, "disagreement"):
            frame([a, b])

    def test_do_not_accept_early_search(self):
        d = projection()
        d["searches"][1]["fetched"] = "2026-12-22T12:59:59Z"
        with self.assertRaisesRegex(ValueError, "search provenance"):
            verify(d)
