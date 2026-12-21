"""The independent recount keeps self comparisons, edits and thresholds exact."""

import unittest

from decision_audit import behavior, choices, tasks, triples, verdicts


def menu():
    return dict(
        keys={
            "1": dict(family="hello", group="target", transferred=[1, 1000]),
            "2": dict(family="lib", group="target", transferred=[2, 1000]),
            "3": dict(family="fast", group="protect", transferred=[0, 1000]),
        },
        tests={"cost": [], "docs_gains": ["doc"], "replace": ["doc"]},
        options={
            "P": dict(edits=4, witnesses=[], forward=False),
            "A": dict(edits=1, witnesses=["doc"], forward=False),
            "B": dict(edits=1, witnesses=[], forward=False),
            "W": dict(edits=0, witnesses=["doc"], forward=False),
            "R": dict(edits=1, witnesses=["doc"], forward=True),
        },
        parent="P",
        whole="W",
        counts={
            "P": {"1": [999, 1000, 1001], "2": [1000] * 3, "3": [920] * 3},
            "A": {"1": [1001, 1002, 1003], "2": [1002] * 3, "3": [900] * 3},
            "B": {"1": [999] * 3, "2": [999] * 3, "3": [890] * 3},
            "W": {"1": [1006] * 3, "2": [1004] * 3, "3": [900, 900, 901]},
            "R": {"1": [996] * 3, "2": [996] * 3, "3": [890] * 3},
            "rebuild": {"1": [900] * 3, "2": [900] * 3, "3": [800, 900, 930]},
        },
    )


class RawMeasurements(unittest.TestCase):
    def test_orders(self):
        x = [dict(repeat=j, instructions=99 - j) for j in (3, 1, 2)]
        self.assertEqual(triples(x), [96, 97, 98])
        with self.assertRaises(ValueError):
            triples(x + x[:1])

    def test_filtering_and_rebuild(self):
        m = menu()
        check = choices(verdicts(m, "cost", 20))
        self.assertEqual(check["median"]["ties"], ["A", "B"])
        self.assertEqual(check["uniform"], ["B"])
        d = choices(verdicts(m, "docs_gains", 20))
        self.assertIsNone(d["high"]["cost"])
        self.assertEqual(d["median"]["ties"], ["A"])
        self.assertEqual(d["uniform"], [])
        self.assertEqual(choices(verdicts(m, "replace", 20))["uniform"], ["R"])
        self.assertEqual(choices(verdicts(m, "docs_gains", 0, rebuilt=True))["uniform"], ["W"])
        self.assertEqual(tasks(m, "docs_gains", omit="hello"), ["2", "3"])
        with self.assertRaises(ValueError):
            tasks(m, "docs_gains", scope="2", omit="lib")
        with self.assertRaises(ValueError):
            verdicts(m, "cost", -1)

    def test_transferred(self):
        m = menu()
        out = choices(verdicts(m, "cost", None))
        self.assertEqual(out["median"]["ties"], ["B"])
        self.assertEqual(out["low"]["ties"], ["A", "B"])
        m["keys"]["1"]["transferred"] = [1, 101_000_000_000]
        m["counts"]["P"]["1"] = [101_000_000_000] * 3
        m["counts"]["W"]["1"] = [101_000_000_002] * 3
        self.assertEqual(verdicts(m, "cost", None)[3]["failed"][1], ["1", "2"])

    def test_observed_symbols(self):
        labels = ["@overaligned_fastcall@8", "_overaligned_stdcall@8", "overaligned_vectorcall@@8"]
        probe = dict(
            abi=[
                dict(target=f"i686-pc-windows-{x}", assembly={"observed": list(labels)})
                for x in ("msvc", "gnu")
            ],
            ui={
                "B": dict(
                    status=1,
                    reports=[
                        dict(
                            level="error",
                            positions=[[6], [7]],
                            children=[dict(level="note", positions=[[11], [16], [21]])],
                        )
                    ],
                ),
                "C": dict(status=0, reports=[]),
                "D": dict(
                    status=0,
                    reports=[
                        dict(
                            level="note",
                            positions=[[20, 17, 20, 23]],
                            message="showing the spans of the path",
                        )
                    ],
                ),
            },
        )
        self.assertEqual(behavior(probe), ["symbol", "diagnostic", "move", "span"])
        probe["abi"][1]["assembly"]["observed"][0] = "@overaligned_fastcall@4"
        probe["ui"]["D"]["reports"][0]["positions"][0][3] = 22
        self.assertEqual(behavior(probe), ["diagnostic", "move"])
