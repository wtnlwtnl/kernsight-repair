"""Test the joins the reader needs before identifying an edit with a cost."""

import unittest

from alert_path import ROOT, at_default, index, local, probes, render


class AlertPathTests(unittest.TestCase):
    def test_cannot_reuse_key(self):
        with self.assertRaisesRegex(ValueError, "multiple rows"):
            index([{"cell": "11"}, {"cell": "011"}])

    def test_limit_is_inclusive(self):
        example = {"parent": [499, 500, 501], "a": [501, 501, 501], "b": [501, 502, 505]}
        self.assertEqual(at_default(example, "a"), 1)
        self.assertEqual(at_default(example, "b"), 0)

    def test_four_distinct_losses(self):
        binaries, tests = probes(ROOT, False)
        whole = set(tests["whole"]["passed"])
        self.assertEqual(len(whole), 4)
        for letter, goal in zip("abcd", ("symbol", "diagnostic", "move", "span"), strict=True):
            self.assertEqual(whole - set(tests["drop-" + letter]["passed"]), {goal})
        self.assertEqual(set(tests["fuse"]["passed"]), whole)
        # On this input deletion passes on cost but loses a diagnostic.
        values = local(ROOT, 283, True, False, binaries)
        self.assertEqual(at_default(values, "drop-b"), 1)
        self.assertEqual(at_default(values, "whole"), 0)

    def test_changed_compiler_blocks_join(self):
        binaries, _ = probes(ROOT, False)
        with self.assertRaisesRegex(ValueError, "binaries differ"):
            local(ROOT, 195, True, False, binaries | {"fuse": binaries["whole"]})

    def test_extra_input_has_no_deletion_data(self):
        binaries, _ = probes(ROOT, False)
        values = local(ROOT, 186, False, False, binaries)
        self.assertEqual(set(values), {"parent", "whole", "joint", "fuse"})

    def test_escaped_embedded_json(self):
        text = render({"label": "</script><div>"})
        self.assertNotIn("</script><div>", text)
        self.assertIn(r"\u003c/script>", text)
        self.assertNotIn("__STUDY__", text)


if __name__ == "__main__":
    unittest.main()
