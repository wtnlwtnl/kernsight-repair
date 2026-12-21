import unittest

from request_lists import classify, parse, strengthened


class ScopeTests(unittest.TestCase):
    def test_menu(self):
        one = (
            "<details>\n<summary>Running triage with 1 benchmark</summary>\n\n* serde-1.1\n</details>"
        )
        self.assertEqual(parse(one), ["serde-1.1"])
        self.assertIsNone(parse("Queued revisions"))
        self.assertEqual(
            parse(
                one.replace("1 benchmark", "2 benchmarks").replace(
                    "</details>", "* abc_def\n</details>"
                )
            ),
            ["abc_def", "serde-1.1"],
        )
        with self.assertRaises(ValueError):
            parse(one + one)
        with self.assertRaises(ValueError):
            parse(one.replace("1 benchmark", "2 benchmarks"))

    def test_finite_support(self):
        a = dict(member=1, count=5, targets=5, row_forced=4)
        b = dict(member=1, count=5, targets=0, row_forced=0)
        self.assertEqual(strengthened([a, b], [1]), (1, 0))
        self.assertEqual(strengthened([dict(a, row_forced=5), b], [1]), (1, 1))
        self.assertEqual(strengthened([dict(a, row_forced=0), b], [1]), (0, 0))
        with self.assertRaises(ValueError):
            strengthened([a, b], [1, 2])

    def test_membership(self):
        self.assertEqual(classify([{"a"}, {"a", "b"}], "a"), "all")
        self.assertEqual(classify([{"a"}, {"a", "b"}], "b"), "some")
        self.assertEqual(classify([{"a"}, {"a", "b"}], "c"), "none")
        self.assertEqual(classify([{"a"}, None], "a"), "unknown")
