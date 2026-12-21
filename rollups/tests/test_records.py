import unittest

from github_events import CUTOFF
from panel import inspect, parse_status, parse_table
from records import ARM, X86, Event, Member, Obs, service_flag
from release import status
from score import detail


def comment(body, i, when="2026-09-20T14:10:00Z", actor="rust-timer"):
    return dict(body=body, id=i, created_at=when, updated_at=when, user={"login": actor})


class JoinTests(unittest.TestCase):
    def test_join(self):
        a, b, c, d, z = [x * 40 for x in "abcde"]

        def table(p, q):
            return (
                "Perf builds for each rolled up PR\n*parent commit*: [old](https://github.com/rust-lang/rust/commit/"
                + p
                + ")\n| #10 | branch |`"
                + q
                + "` |\n| #20 | failure |\n"
            )

        def url(p, q):
            return (
                "https://perf.rust-lang.org/compare.html?start="
                + p
                + "&end="
                + q
                + "&stat=instructions:u"
            )

        posts = [
            comment(table(b, d), 2),
            comment(table(a, c), 3),
            comment(table(a, d), 4),
            comment(url(a, z) + "\n### Overall result: regressions and improvements", 5),
            comment(url(a, c), 6, CUTOFF),
            comment(url(a, c), 7, actor="other"),
            comment(url(b, c), 8),
        ]
        records = {
            10: {
                "notifications": [
                    dict(createdAt="2026-09-20T14:15:00Z", body=url(a, d), databaseId=15),
                    dict(createdAt=CUTOFF, body=url(a, c), databaseId=1),
                ]
            }
        }
        ev = inspect(dict(pr=30, members=[10, 20]), a, z, posts[::-1], records)
        self.assertEqual(ev["status"], "mixed")
        self.assertEqual(ev["members"][0]["sha"], d)
        self.assertEqual(ev["members"][0]["result"]["id"], 15)
        self.assertEqual(ev["members"][0]["table"], 4)
        self.assertIsNone(ev["members"][1]["sha"])
        with self.assertRaises(ValueError):
            parse_table(table(a, c) + table(a, d))
        self.assertEqual(parse_status("### Overall result: no relevant changes"), "neutral")

    def test_status(self):
        x = {
            "is_contiguous": True,
            "b": dict(pr=1, date="2026-10-19T17:00:00Z", type="try"),
            "compile_comparisons": [{}],
        }
        member = {"verified_parent_and_title": 1}
        self.assertEqual(status(2, member, 1, x), "ok")
        self.assertEqual(status(2, member, 2, x), "pr-disagrees")
        self.assertEqual(status(2, member, 1, x | {"is_contiguous": False}), "parent-or-type")
        self.assertEqual(status(2, {"verified_parent_and_title": 0}, 1, x), "git-unverified")
        self.assertEqual(status(2, member, 1, x | {"compile_comparisons": []}), "empty")
        x["b"]["date"] = CUTOFF
        self.assertEqual(status(2, member, 1, x), "after-cutoff")


class MeasurementTests(unittest.TestCase):
    def test_threshold(self):
        self.assertFalse(service_flag(100000, 100009, 0))
        self.assertTrue(service_flag(100000, 100010, 0))
        self.assertFalse(service_flag(100000, 100100, 0.001))
        self.assertTrue(service_flag(100000, 100300, 0.001))
        self.assertFalse(service_flag(100000, 100200, 0.001, 2))
        self.assertTrue(service_flag(100000, 99800, 0.001))
        self.assertTrue(Obs(100000, 100200, True, 0.001).hit(bp=20))
        self.assertFalse(Obs(100000, 100199, True, 0.001).hit(bp=20))

    def test_missing_not_negative(self):
        cells = {
            i: dict(target=ARM if i == 3 else X86, category="primary", benchmark="b")
            for i in (1, 2, 3)
        }
        y = Obs(100, 103, True, 0.001)
        mix = Obs(101, 104, True, 0.001)
        meta = [Member(30, 10, 2, True, True), Member(40, 5, 0, True, True)]
        e = Event(1, {}, cells, meta, {1: y, 2: y, 3: y}, [{1: y, 2: mix}, {1: y}])
        self.assertEqual(e.flags(), (1, 2))
        self.assertEqual(e.common(e.flags()), (1,))
        self.assertEqual(e.bits(e.flags()), ([1, 1], [2, 2]))
        self.assertEqual(e.orders(), {"roster": [0, 1], "churn": [0, 1], "path": [1, 0]})
        with self.assertRaises(ValueError):
            detail(e, e.flags(), "exact")
        e.data = [{1: y, 2: Obs(100, 97, True, 0.001)}, {1: Obs(100, 100, False, 0.001), 2: y}]
        self.assertEqual(detail(e, e.flags(), "exact")["gain"], 1)
        self.assertEqual(detail(e, e.flags(), "benchmark", by_name=True)["gain"], 0)
