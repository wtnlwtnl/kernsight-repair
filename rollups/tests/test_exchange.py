import hashlib
import unittest

from decisions import Cost
from exchange_results import BLOBS, blob_digests, comparisons, order


class ComponentProbe(unittest.TestCase):
    def test_intervention_order(self):
        for n in (1, 2, 7, 166904):
            self.assertEqual(order(n), order(str(n)))
            self.assertEqual(sorted(order(n)), ["pp", "pt", "tp", "tt"])

    def test_controlled_contrasts(self):
        counts = {
            key: Cost(n - 1, n, n + 1)
            for key, n in dict(pp=10000, pt=9950, tp=10020, tt=9970).items()
        }
        rows = {r["contrast"]: r for r in comparisons(counts)}
        self.assertEqual(rows["diagonal"]["median_bp"], -30)
        self.assertEqual(rows["library_p"]["median_bp"], -50)
        self.assertEqual(rows["compiler_p"]["median20"], 1)
        self.assertEqual(rows["compiler_p"]["range20"], 0)
        self.assertEqual(rows["compiler_t"]["median20"], 1)
        self.assertLess(rows["library_t"]["range_bp"], 0)
        counts["pt"] = None
        missing = {r["contrast"] for r in comparisons(counts) if not r["available"]}
        self.assertEqual(missing, {"library_p", "compiler_t"})

    def test_known_generated_inputs(self):
        expected = blob_digests()
        patterns = bytes(range(256)), bytes(range(ord("a"), ord("z")))
        for key, pattern in zip(BLOBS, patterns, strict=True):
            size = 30 * 1024 * 1024
            actual = (pattern * (size // len(pattern) + 1))[:size]
            self.assertEqual(expected[key], hashlib.sha256(actual).hexdigest())
