"""Fixed-size input construction, triplicates and the direction of the gap."""

import re
import unittest
from collections import Counter
from itertools import product

from reader_effects import compare, contrast, plan, suppression
from reader_shapes import FLAGS, METER, TAG, WIDTHS, fixture, menu
from scaling_results import triplet
from site_inputs import sha


class ReaderControls(unittest.TestCase):
    def test_all_source_bytes_and_visits(self):
        self.assertEqual(plan()["fixed"]["inputs"], list(menu()))
        for width in WIDTHS:
            one, two, ordinary = [fixture(s, width).decode() for s in ("one", "two", "ordinary")]
            self.assertEqual(len(one), len(two))
            self.assertEqual(one.replace(TAG, ""), ordinary)
            self.assertEqual(sorted(one), sorted(two))
            for source, distinct in ((one, width // 2), (two, width)):
                bodies = re.findall(r"fn [ab]\(.*?\n\}", source, flags=re.S)
                self.assertEqual(len(bodies), 2)
                fields = Counter()
                for text in bodies:
                    v = re.findall(r"v \^= x\.f(\d+);", text)
                    self.assertEqual((len(v), len(set(v))), (width, distinct))
                    fields.update(map(int, v))
                self.assertEqual(fields, {k: 2 for k in range(width)})

    def test_silent_diagnostics_do_not_imply_equal_snapshots(self):
        empty = sha(b"")
        first = dict(status=0, snapshots=[[8, 8, 8]], stderr_bytes=1, stderr=sha(b"1"), stdout=empty)
        record = dict(setting=next(menu()), tools={}, cpu=0, runs=[first])
        second = dict(first, stderr_bytes=0, stderr=empty)
        paired = dict(record, runs=[second])
        self.assertEqual(suppression(record, paired), dict(same_snapshots=1, silent=1))
        second["snapshots"] = []
        self.assertEqual(suppression(record, paired), dict(same_snapshots=0, silent=1))
        second["stdout"] = sha(b"2")
        self.assertEqual(suppression(record, paired)["silent"], 0)
        with self.assertRaisesRegex(ValueError, "worker"):
            suppression(record, dict(paired, cpu=1))

    def test_eight_cell_contrast(self):
        vals = [(2000 + 31 * i, 2001 + 32 * i, 2001 + 35 * i) for i in range(8)]
        vals[0] = (1900, 1950, 2000)
        vals[-1] = (6000, 8500, 9000)
        cost = list(map(triplet, vals))
        changes = {
            ("one", 614): cost[0] - cost[1],
            ("two", 614): cost[2] - cost[3],
            ("one", 8): cost[4] - cost[5],
            ("two", 8): cost[6] - cost[7],
        }
        [row] = contrast(changes)

        def diff(q):
            a, b, c, d, e, f, g, h = q
            return (a - b - c + d) - (e - f - g + h)

        possible = [diff(s) for s in product(*vals)]
        self.assertEqual(
            (row["primary"], row["low"], row["high"], row["change"]),
            (1, min(possible), max(possible), diff([x.mid for x in cost])),
        )

    def test_failed_run_cannot_count_toward_saving(self):
        setting = next(menu())
        runs = [
            dict(
                version=k,
                started=1,
                ended=1,
                status=0,
                stdout="1" * 64,
                stderr="2" * 64,
                stderr_bytes=2,
                snapshots=[],
            )
            for k in setting["order"]
        ]
        for r in runs[1:]:
            r["instructions"] = 1000 if r["version"] == "base" else 998
        rec = dict(setting=setting, tools={}, argv=list(FLAGS), collector=METER, cpu=0, runs=runs)
        self.assertEqual(compare(setting, rec, {}, 1)[1]["pass20"], 1)
        runs[3]["stderr"] = "3" * 64
        self.assertEqual(compare(setting, rec, {}, 1)[0]["changed"], 1)
        runs[3]["status"] = 1
        diagnosis, stats, delta = compare(setting, rec, {}, 1)
        self.assertEqual((diagnosis["errors"], stats, delta), (1, None, None))
