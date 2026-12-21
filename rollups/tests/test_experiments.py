"""Known-outcome unit tests for the two source designs and the transport exercise."""

import unittest
from copy import deepcopy

import factorial_results as factorial
import powerset_results as power
import transport
from decisions import Cost, Menu


class MatchedBinaryTests(unittest.TestCase):
    def test_nested(self):
        data = {k: Cost(v - 1, v, v + 1) for k, v in dict(a=10000, p=10003, w=10004, b=10010).items()}
        at_zero = transport.comparisons(data)
        self.assertEqual([at_zero[k] for k in ("ba", "two", "three")], [1, 1, 1])
        separated = transport.comparisons(data, conservative=True)
        self.assertEqual([separated[k] for k in ("ba", "two", "three")], [1, 1, 0])
        threshold = transport.comparisons(data, 10)
        self.assertEqual([threshold[k] for k in ("ba", "two", "three")], [1, 0, 0])
        data["b"] = data["a"]
        self.assertFalse(transport.comparisons(data)["ba"])

    def test_summary_with_mismatched_availability(self):
        cases = [dict(event=i, motivated=int(i == 1), budget=1, scenario="full") for i in [1, 2, 3]]
        outcomes = [
            dict(
                event=i,
                condition=name,
                statistic="median",
                margin_bp=0,
                ba_bp=1,
                bp_bp=0,
                wp_bp=1,
                ba=1,
                bp=0,
                wp=1,
                two=0,
                three=0,
            )
            for name, ids in [("original", [1, 3]), ("controlled", [2, 3])]
            for i in ids
        ]
        result, pairs = transport.summary(cases, outcomes)
        self.assertEqual([x["missing"] for x in result if x["scope"] == "all"], ["2", "1"])
        common = [x for x in pairs if x["scope"] == "all" and x["test"] == "three"]
        self.assertEqual((common[0]["n"], common[0]["p00"]), (1, 1))


class InterventionTests(unittest.TestCase):
    def test_rustdoc(self):
        r = dict(
            source=dict(
                label="1011",
                tree=power.TREES["1011"]["compiled"],
                content=power.TREES["1011"]["content"],
            ),
            tools={"rustc": "-", "rustdoc": "-"},
            binaries=dict(driver="-", rustc="-", rustdoc="-", sysroot="-"),
            witness=dict(
                entries=["Type"],
                links=["struct.Type.html"],
                summaries=["foo baz"],
                structure=True,
                preserved=False,
            ),
        )
        self.assertEqual(power.check_build("1011", r)["preserved"], 0)
        for field, name in (("tools", "rustdoc"), ("binaries", "sysroot")):
            incomplete = {**r, field: {k: v for k, v in r[field].items() if k != name}}
            with self.assertRaisesRegex(ValueError, "unexpected compiler inventory"):
                power.check_build("1011", incomplete)
        r["witness"]["preserved"] = True
        with self.assertRaises(ValueError):
            power.check_build("1011", r)

    def test_membership(self):
        self.assertEqual(len(power.ALERTS), 14)
        self.assertEqual(len(power.PRIMARY), 4)
        self.assertEqual(len(power.CORE), 5)
        self.assertEqual(len(set(power.META) - set(power.ALERTS)), 4)
        # Four matches each for B and C. Roster order selects B.
        self.assertEqual(power.leaders(power.ALERTS), "B")
        self.assertEqual(power.ADDITIONS, dict(A="1000", B="0100", C="0010", D="0001"))

    def test_complete_cube(self):
        d = {k: Cost(1000, 1000, 1000) for k in power.META}
        points = {bits: d.copy() for bits in power.STATES.values()}
        points["1111"][14] = Cost(1003, 1003, 1003)
        builds = [dict(state=k, preserved=int(k[1])) for k in points]
        builds.append(dict(state="rebuild", preserved=1))
        table = Menu(points, "0000", power.STATES, power.ADDITIONS)
        result = power.analyze(table, d, builds, [])
        at_target = {
            r["variation"]: r
            for r in result["stability"]
            if r["condition"] == "cost" and r["tolerance"] == "0.2%" and not r["omitted"]
        }
        self.assertEqual(at_target["original"]["high"], 1)
        self.assertEqual(at_target["rebuild"]["high"], 0)
        builds[-1]["preserved"] = 0
        with self.assertRaisesRegex(ValueError, "changed W eligibility"):
            power.analyze(table, d, builds, [])
        self.assertEqual(len(result["pairs"]), 32 * 18)
        self.assertEqual(len(result["errors"]), 16 * 18 * 4)
        self.assertEqual(
            {r["n"] for r in result["prediction"] if r["scope"] == "all" and r["group"] == "common"},
            {6 * 14},
        )
        focus = [
            r
            for r in result["search"]
            if r["scope"] == "all"
            and r["tolerance"] == "0.2%"
            and r["method"] == "observed"
            and r["condition"] == "docs"
        ]
        for r in focus:
            self.assertEqual(r["min_edits"], 1)
            self.assertEqual(r["n_solved"], 0)
            self.assertEqual(r["ties"], "0111 1101 1110")

    def test_paired_output_ratios(self):
        d = {k: Cost(99, 100, 101) for k in factorial.INPUTS}
        obj = factorial.as_menu({k: d.copy() for k in factorial.ORDER if k != "repeat"})
        links = deepcopy(obj)
        obj.values["A-111"]["hello_debug"] = Cost(101, 102, 104)
        links.values["A-111"]["hello_debug"] = Cost(109, 110, 111)
        rows = list(factorial.paired_modes(obj, links))
        self.assertEqual(len(rows), 96)
        sample = next(
            r
            for r in rows
            if r["effect"] == "A" and r["right"] == "repeat" and r["input"] == "hello_debug"
        )
        self.assertEqual((sample["object_bp"], sample["link_bp"]), (200, 1000))
        self.assertAlmostEqual(sample["excess_bp"], 10000 * (110 / 102 - 1))
        self.assertAlmostEqual(sample["min_excess_bp"], 10000 * (109 * 99 / 101 / 104 - 1))
        self.assertAlmostEqual(sample["max_excess_bp"], 10000 * (111 * 101 / 99 / 101 - 1))
        # Reversing the paired comparison should invert the ratio.
        back = next(
            r
            for r in rows
            if r["effect"] == "A_to_R" and r["left"] == "repeat" and r["input"] == "hello_debug"
        )
        self.assertAlmostEqual((1 + sample["excess_bp"] / 10000) * (1 + back["excess_bp"] / 10000), 1)

    def test_bundled_cube(self):
        d = {k: Cost(200, 200, 200) for k in factorial.INPUTS}
        flags = [
            dict(state=k, spelling=int(not k.startswith("Z")), all_four=int(k == "R-111"))
            for k in factorial.ORDER
        ]
        m = factorial.as_menu({k: d.copy() for k in factorial.ORDER if k != "repeat"})
        m.values["A-111"]["hello_opt"] = Cost(201, 201, 201)
        result = factorial.summarize(
            {"object": m, "link": deepcopy(m)}, dict(builds=flags, counts=[])
        )
        self.assertEqual(len(result["pairs"]), 2 * 8 * 6 * 6)
        self.assertEqual({r["n"] for r in result["prediction"]}, {11 * 5})
        self.assertEqual(m.states["AC"], "Z-101")
        self.assertEqual(m.replacements["AD"], "R-110")
        self.assertEqual(m.whole, "A-111")
        self.assertTrue(
            all(
                r["ties"] == "R-111" for r in result["decisions"] if r["condition"] == "all_witnesses"
            )
        )
