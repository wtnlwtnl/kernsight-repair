import unittest

from request_lists import classify, parse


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

    def test_membership(self):
        self.assertEqual(classify([{"a"}, {"a", "b"}], "a"), "all")
        self.assertEqual(classify([{"a"}, {"a", "b"}], "b"), "some")
        self.assertEqual(classify([{"a"}, {"a", "b"}], "c"), "none")
        self.assertEqual(classify([{"a"}, None], "a"), "unknown")
