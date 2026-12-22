import unittest

from component_files import DRIVER, IDS, INSTALL, PAIRS, described, hybrid, inventory, loads, target
from component_results import contrasts, effects
from decisions import Cost


class Components(unittest.TestCase):
    def test_rebuild_all_original_file_digests(self):
        records = {r["label"]: r for r in inventory(False)}
        self.assertEqual(records["whole"]["different"], 0)
        for k in ("drop-a", "drop-d", "joint", "both", "replacement"):
            self.assertEqual([records[k][i] for i in ("different", "driver", "targets")], [1, 1, 0])
        for k in ("drop-b", "drop-c"):
            self.assertEqual(records[k]["targets"], 53)
        self.assertEqual([len(x) for x in loads().values()], [9, 1])

    def test_swap_all_target_files_and_no_tools(self):
        for key in PAIRS:
            files = hybrid(key)
            a, b = [INSTALL[IDS[letter]] for letter in key]
            self.assertEqual(target(files), target(b))
            self.assertNotEqual(target(files), target(a))
            for k in (DRIVER, "bin/rustc", "bin/rustdoc"):
                self.assertEqual(files[k], a[k])
            self.assertNotIn(described(files)["sysroot"], [described(d)["sysroot"] for d in (a, b)])

    def test_two_paths_sum_to_total(self):
        for ww, dw, wd, dd in ((10000, 9980, 9990, 9951), (21, 22, 25, 20)):
            r = effects(ww, dw, wd, dd)
            self.assertEqual(r["tools_w"] + r["libs_d"], r["total"])
            self.assertEqual(r["libs_w"] + r["tools_d"], r["total"])
            self.assertEqual(r["tools_w"] - r["tools_d"], r["interaction"])
            self.assertEqual(r["libs_w"] - r["libs_d"], r["interaction"])

    def test_shared_whole_in_denominator(self):
        # The least possible (W - 9980)/W is 20 bp, attained at W = 10000.
        # Using a different W in the denominator would miss the inclusive boundary.
        values = [Cost(10000, 10030, 10040), *[Cost(9980, 9980, 9980)] * 3]
        rows = {r["effect"]: r for r in contrasts(values)}
        self.assertEqual(rows["total"]["low"], 20.0)
        self.assertEqual(rows["total"]["always_saves"], 1)
        self.assertEqual(rows["libs_d"]["always_small"], 1)

    def test_one_or_zero_accepted_hybrids(self):
        raw = effects(10000, 9980, None, 9950)
        self.assertEqual(raw, dict(total=50, tools_w=20, libs_d=30))
        self.assertEqual(effects(10000, None, 9980, 9950), dict(total=50, tools_d=30, libs_w=20))
        self.assertEqual(effects(10000, None, None, 9950), dict(total=50))
        w = Cost(10000, 10001, 10500)
        dw = Cost(9958, 9970, 9980)
        dd = Cost(9940, 9942, 9950)
        actual = {r["effect"]: r for r in contrasts([w, dw, None, dd])}
        self.assertEqual(actual["tools_w"]["always_saves"], 1)
        self.assertEqual(actual["libs_d"]["always_saves"], 0)
        self.assertEqual(actual["libs_d"]["saves"], 1)
        self.assertEqual(actual["libs_d"]["low"], float(80000 / 10500))
        self.assertEqual(actual["libs_d"]["high"], 40)
        self.assertEqual(actual["total"]["low"], 50)
        self.assertEqual([r["effect"] for r in contrasts([w, None, None, dd])], ["total"])
