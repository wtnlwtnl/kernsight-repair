"""New runs must enforce simultaneous movement on the same inputs."""

import unittest
from copy import deepcopy

from confirmation_inputs import HERE
from confirmation_results import compare, events
from decisions import Cost
from records import rows
from transport import CONTROLS, command


class MatchedChoices(unittest.TestCase):
    def test_legacy_sensitivity(self):
        affected = [r for r in rows(HERE / "legacy.csv") if int(r["excluded"]) > 0]
        self.assertEqual(len(affected), 7)
        self.assertEqual(sum(int(r["excluded"]) for r in affected), 24)
        self.assertEqual(sum(int(r["d_without"]) == 0 for r in affected), 2)
        self.assertFalse(
            any(int(r["complete_original"]) or int(r["complete_without"]) for r in affected)
        )

    @staticmethod
    def values(**kw):
        return {name: Cost(mid - 1, mid, mid + 1) for name, mid in kw.items()}

    def test_equality_and_range(self):
        values = self.values(p=10000, w=10024, r=10020, s=10019)
        x = compare(values, 20, False)
        self.assertEqual((x["match_r"], x["match_s"], x["difference"]), (1, 0, 1))
        y = compare(values, 20, True)
        self.assertEqual((y["wp"], y["rp"], y["sp"]), (1, 0, 0))

    def test_bundle_must_increase(self):
        values = self.values(p=10000, w=10000, r=10080, s=9997)
        x = compare(values, 0, False)
        self.assertEqual((x["rp"], x["rs"], x["wp"], x["difference"]), (1, 1, 0, 0))
        values["w"] = values["r"]
        values["r"], values["s"] = values["s"], values["r"]
        self.assertEqual(compare(values, 20, True)["difference"], -1)

    def test_no_unobserved_denominators(self):
        row = dict(
            window="later",
            event=167769,
            workers=1,
            margin=20,
            estimate="median",
            cell=595,
            wp=1,
            match_r=1,
            match_s=0,
        )
        self.assertEqual(list(events([row])), [])
        full = list(
            events([row, dict(row, cell=597, match_r=0, match_s=1), dict(row, cell=723, match_s=1)])
        )
        self.assertEqual((full[0]["both"], full[0]["r"], full[0]["s"]), (1, 2, 2))
        self.assertEqual(full[0]["difference"], 0)

    def test_legacy_option_is_explicit(self):
        record = dict(
            tool="rustc",
            cargo_args=["rustc", "--locked"],
            argv=["-Zthreads=4", "-Zincremental-verify-ich"],
            controls=CONTROLS,
            runs=[],
            cpu=[1],
        )
        item = dict(profile="debug", scenario="full", local_workers=4)
        command(record, item, True)
        with self.assertRaises(ValueError):
            command(record, dict(item, local_workers=1), True)
        duplicate = deepcopy(record)
        duplicate["argv"].append("-Zthreads=1")
        with self.assertRaises(ValueError):
            command(duplicate, item, True)
