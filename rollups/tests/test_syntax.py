import unittest

from syntax_inputs import inputs, macro
from syntax_results import compare, summarized


def record(name, **override):
    return dict(
        dict(name=name, source="a" * 64, status=1, stderr="x", stdout="", positions=[], crash=0),
        **override,
    )


class TestGenerated(unittest.TestCase):
    def test_products_include_equal_macro_text(self):
        cases = list(inputs())
        self.assertEqual(len(cases), 992)
        self.assertEqual(len({k for _, k, _ in cases}), 992)
        self.assertEqual(len({t for c, _, t in cases if c == "parse"}), 864)
        self.assertEqual(len({t for c, _, t in cases if c == "macro"}), 116)
        self.assertNotEqual(macro(31, 0, 0), macro(31, 1, 0))
        self.assertIn("$t0 $t1 $t2 $t3 $t4", macro(31, 1, 0))
        self.assertIn("p!(c, ::, b, ::, a)", macro(31, 1, 0))
        self.assertIn("a :: b :: c", macro(0, 1, 1))

    def test_positions_change_with_unchanged_exit(self):
        before = record("macro-10001-0-1", positions=[[1, 1, 1, 4]])
        after = record("macro-10001-0-1", positions=[[1, 1, 1, 6]], stderr="y")
        r = compare("example", after, before)
        self.assertEqual((r["status_diff"], r["position_diff"], r["any_change"]), (0, 1, 1))
        s = list(summarized("example", [(r, "a")]))[0]
        self.assertEqual((s["unexpected_macro_status"], s["stderr_diff"]), (0, 1))

    def test_common_crash_is_not_a_success(self):
        x = record("expr-0-1-2", crash=1, status=101)
        r = compare("example", x, x)
        self.assertEqual(r["any_change"], 0)
        t = list(summarized("example", [(r, "a"), (r, "a")]))
        self.assertEqual(t[-1]["family"], "all_parse")
        changed = dict(r, after=1, position_diff=1, any_change=1)
        repeated = list(summarized("example", [(changed, "a"), (changed, "a"), (r, "b")]))[0]
        self.assertEqual(repeated["position_diff"], 2)
        self.assertEqual(repeated["distinct_rejections"], 1)
        self.assertEqual(repeated["shifted_sources"], 1)
        self.assertEqual(repeated["changed_sources"], 1)
        for row in t:
            self.assertEqual((row["success"], row["crash"], row["distinct_sources"]), (0, 2, 1))
        with self.assertRaises(ValueError):
            compare("example", dict(x, source="wrong"), x)
