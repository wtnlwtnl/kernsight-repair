import unittest
from fractions import Fraction

from decisions import Cost
from peek_results import X, contract, maximum
from repair_results import difference


class PeekPolicy(unittest.TestCase):
    def setUp(self):
        self.p = dict.fromkeys(X, Cost(9900, 10000, 10100))
        self.y = dict.fromkeys(X, Cost(10001, 10019, 10020)) | {"path8": Cost(10010, 10020, 10025)}

    def test_05_levels_and_witness(self):
        result = list(contract("peek", "link", self.y, self.p, 1))
        at20 = {v["estimate"]: v for v in result if v["cap_bp"] == 20}
        self.assertEqual([at20[k]["feasible"] for k in ("low", "median", "high")], [1, 1, 0])
        self.assertEqual(at20["median"]["bottleneck"], "path8")
        fail = list(contract("removed", "object", self.y, self.p, 0))
        self.assertFalse(any(x["feasible"] for x in fail))
        self.assertTrue(any(x["performance"] for x in fail))

    def test_critical_fraction_and_ties(self):
        self.y["hello_debug"] = self.y["path8"]
        self.assertEqual(
            maximum(self.y, self.p, "median"), (Fraction(1, 500), ["hello_debug", "path8"])
        )
        self.assertEqual(maximum(self.y, self.p, "low"), (0, []))
        self.assertEqual(maximum(self.y, self.p, "high")[0], Fraction(125, 9900))

    def test_incomplete_and_shared(self):
        self.y["unused"] = None
        self.assertEqual(maximum(self.y, self.p, "median"), (None, []))
        self.assertTrue(
            all(q["feasible"] is None for q in contract("peek", "link", self.y, self.p, 1))
        )
        s = self.p["path8"]
        self.assertEqual(difference(s, s)["high_pct"], 0)
        self.assertGreater(difference(s, Cost(*s))["high_pct"], 0)
