import copy
import json
import unittest

from metadata_repeat import repeat
from metadata_results import BASE, changes, check_record, modes, project, summarize, versions


def example(crate, n, m, profile="check"):
    k = profile, crate
    return {k: {"bytes": n, "features": []}}, {k: {"bytes": m, "features": []}}


class Metadata(unittest.TestCase):
    def test_scope(self):
        hashes = versions()
        self.assertEqual(len(hashes), 9)
        self.assertIn("165244", hashes)
        self.assertEqual(hashes["164484"], "e9522e30768ebf0b779e27bfe172b8c48426ab0c")
        source, _, deps = project()
        self.assertEqual(source, "0728fc33c5c32110f9bd37976d6d7914ed658018da01e62628169a532feb0f29")
        self.assertEqual(deps["tokio"], "1.53.1")
        self.assertIn("--locked", modes("check"))
        self.assertIn("--release", modes("release"))
        with self.assertRaises(ValueError):
            modes("debug")

    def test_two_directories(self):
        pairs, summary = repeat(BASE / "observations", BASE / "repeat")
        self.assertEqual(len(pairs), 180)
        self.assertEqual(len(summary), 36)
        self.assertTrue(all(d["delta_shift"] == d["delta2"] - d["delta1"] for d in pairs))
        self.assertTrue(all(d["delta_shift"] == 0 for d in pairs))
        self.assertTrue(any(d["shift"] != 0 for d in pairs))
        self.assertTrue(all(d["same_digest"] == 0 for d in pairs))

    def test_grouping_denominator_and_threshold(self):
        shifts = []
        for crate, n, m in (
            ("tokio", 80, 100),
            ("tokio-util", 200, 200),
            ("itoa", 101, 100),
            ("ryu", 100, 100),
        ):
            shifts.extend(changes("toy", *example(crate, n, m)))
        shifts.extend(changes("toy", *example("tokio", 200, 100, "release")))
        c = summarize("toy", "check", "cited", shifts)
        self.assertEqual(c["median_pct"], -10)
        self.assertEqual((c["smaller"], c["tied"], c["larger"], c["reduced_ten"]), (1, 1, 0, 1))
        c = summarize("toy", "check", "additional", shifts)
        self.assertEqual((c["median_pct"], c["reduced_ten"]), (0.5, 0))
        c = summarize("toy", "release", "cited", shifts)
        self.assertEqual(c["median_pct"], 100)

    def test_changed_features(self):
        a, b = example("tokio", 100, 100)
        b["check", "tokio"]["features"].append("rt")
        with self.assertRaisesRegex(ValueError, "feature mismatch"):
            list(changes("toy", a, b))

    def test_reject_changes_in_record(self):
        ref = json.loads((BASE / "observations/164484.json").read_bytes())
        rev = versions()["164484"]
        check_record(ref, "164484", rev)
        for mutate in (
            lambda r: r["products"][1]["files"].pop(),
            lambda r: r["products"].reverse(),
            lambda r: r["env"].update(CARGO_INCREMENTAL="1"),
            lambda r: r["products"][1]["files"][0].update(opt="0"),
            lambda r: r["products"][1]["files"][0].update(bytes=0),
            lambda r: r["products"][0].update(lock="f" * 64),
            lambda r: r["products"][0]["files"].__setitem__(1, r["products"][0]["files"][0]),
        ):
            row = copy.deepcopy(ref)
            mutate(row)
            with self.assertRaises(ValueError):
                check_record(row, "164484", rev)
