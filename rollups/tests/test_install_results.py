"""Balance, observation units and missing pairs for the reinstall series."""

import unittest
from collections import Counter
from itertools import permutations

from install_results import INSTALL, combine, schedule, verify_set
from native_results import INPUTS, SECOND_NAMES


class InstallationDesign(unittest.TestCase):
    def test_positions_and_orders(self):
        orders = ["".join(p) for p in permutations(SECOND_NAMES)]
        self.assertCountEqual(INSTALL, orders)
        counts = Counter()
        for i in range(24):
            places = Counter()
            for b in range(4):
                rows = schedule(i, b)
                for task in INPUTS:
                    order = "".join(r for t, r in rows if t == task)
                    self.assertIn(order, orders)
                    counts[task, order] += 1
                    for position, role in enumerate(order):
                        places[task, role, position] += 1
            self.assertEqual(set(places.values()), {1})
            self.assertEqual(len(places), len(INPUTS) * 16)
        self.assertEqual(set(counts.values()), {4})
        self.assertEqual(len(counts), len(INPUTS) * 24)
        for a in SECOND_NAMES:
            for b in SECOND_NAMES:
                if a != b:
                    self.assertEqual(sum(p.index(a) < p.index(b) for p in INSTALL), 12)

    def test_collect_one_observation_per_installation(self):
        rows = [dict(pairs=4, median_pct=v) for v in (-2, 0, 4)]
        val = combine([*rows, dict(pairs=3, median_pct=50)], 4)
        self.assertEqual((val["complete"], val["faster"], val["slower"]), (3, 1, 1))
        self.assertEqual((val["q25"], val["median_pct"], val["q75"]), (-1, 0, 2))
        self.assertEqual(val["maximum"], 4)

    def test_mislabelled_sequence_or_binaries_rejected(self):
        def block(i, warm):
            runs = [
                dict(
                    task=t,
                    role=r,
                    status=0,
                    output=True,
                    failure=None,
                    elapsed_ns=5,
                    user_us=1,
                    system_us=0,
                )
                for t, r in schedule(0, i, warmup=warm)
            ]
            return dict(number=i, runs=runs, started=1, ended=2)

        item = dict(
            install=0,
            order=INSTALL[0],
            started=0,
            ended=3,
            warmup=[block(i, True) for i in range(2)],
            blocks=[block(i, False) for i in range(4)],
            binaries=dict(SECOND_NAMES),
        )
        spec = dict(builds={r: dict(binaries=r) for r in SECOND_NAMES.values()})
        verify_set(item, 0, spec)
        with self.assertRaises(ValueError):
            verify_set(item | dict(order=INSTALL[1]), 0, spec)
        with self.assertRaises(ValueError):
            verify_set(item | dict(binaries=item["binaries"] | {"x": "different"}), 0, spec)
        item["blocks"][1]["runs"].reverse()
        with self.assertRaises(ValueError):
            verify_set(item, 0, spec)
