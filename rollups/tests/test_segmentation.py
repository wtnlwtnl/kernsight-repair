import gzip
import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from records import X86, Event, Member, Obs
from segmentation import (
    HORIZONS,
    blocks,
    decode,
    directions,
    encode,
    full_trigger,
    inventory,
    panel,
    prefix_ok,
    recompute,
    retained,
    samples,
    selection,
    unpack,
)


def example():
    flagged = Obs(100, 105, True, 0)
    plain = Obs(100, 101, False, 1)
    cells = {k: dict(target=X86, benchmark="b") for k in range(4)}
    whole = {k: flagged for k in range(3)} | {3: plain}
    a = [100] * 24 + [105] * 20
    traces = {k: tuple(a) for k in (0, 1, 2)} | {3: tuple([100] * 24 + [101] * 20)}
    meta = [Member(4, 0, 1, True, True), Member(9, 0, 1, True, True)]
    rows = [{k: flagged if k in s else plain for k in cells} for s in ((0, 1), (2,))]
    e = Event(123, dict(base="P", version="W"), cells, meta, whole, rows)
    return e, {"P": 23, "W": 24}, traces


class SegmentChecks(unittest.TestCase):
    def test_split_gaps_and_index(self):
        seq = (1,) * 23 + (None,) * 2 + (2,) * 24 + (None,) + (3,) * 25
        self.assertEqual(list(blocks(seq)), [(25, (2,) * 24), (50, (3,) * 25)])
        # Adjacent observations can differ from segment means.
        self.assertEqual(directions((1, 1, 8, 4, 9, 9, 4, 4), [3, 6]), {3: 1, 6: -1})
        self.assertEqual(directions((4, 8, 5, 7), [2]), {2: 0})
        self.assertEqual(directions((7, 2), []), {})

    def test_cut_validation(self):
        x = (100,) * 26 + (101,) * 24
        self.assertEqual(unpack("ok,26", x, "pelt"), ("ok", [26]))
        for s in ("ok,26,26", "ok,25,3", "ok,0", "ok,50", "failed,2", "cap,1", "constant"):
            with self.assertRaises(ValueError):
                unpack(s, x, "pelt")
        self.assertTrue(selection((1, 1))["both"])
        self.assertFalse(selection((0, 1))["both"])

    def test_common_support_with_no_future_data_in_short_fit(self):
        e, loc, t = example()
        self.assertEqual(panel(e), ((0, 1, 2), (3,)))
        self.assertTrue(prefix_ok(e, 0, t[0], 24))
        self.assertFalse(prefix_ok(e, 0, t[0][:-1], 24))
        self.assertFalse(prefix_ok(e, 0, (None,) + t[0][1:], 24))
        self.assertFalse(prefix_ok(e, 0, t[3], 24))
        rows = list(samples(loc, t, [e]))
        self.assertEqual(len(rows), 4 + 4 * len(HORIZONS))
        for (n, k, i, h), x in rows:
            self.assertEqual(x, t[k][: 24 + h] if n else t[k])
            self.assertEqual(i, 0)

    def test_ties_and_empty_trigger(self):
        e, _, _ = example()
        keys = e.flags()
        tie = retained(e, keys, [0, 2])
        self.assertEqual((tie["common"], tie["loss_min"], tie["loss_max"]), (1, 0, 1))
        forced = retained(e, keys, [2])
        self.assertEqual((forced["common"], forced["loss_min"], forced["loss_max"]), (0, 1, 1))
        empty = retained(e, keys, [])
        self.assertEqual((empty["best"], empty["gain"]), (0, 0))
        self.assertIsNone(empty["loss_min"])
        self.assertIsNone(empty["common"])

    def test_rollup_independent_cuts_and_retraction(self):
        e, where, t = example()
        series = list(samples(where, t, [e]))

        class Sample:
            events = {e.pr: e.row}

            def cohort(self):
                return iter([e])

        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "cuts.txt.gz"
            with gzip.open(p, "wt") as f:
                for idx, x in series:
                    tag = ",".join(map(str, idx))
                    # Full support for all cells, but an early cut on key 0 retracts.
                    status = "ok" if idx[3] in (5, 10, 20) and idx[1] == 0 else "ok,24"
                    f.write(
                        tag + "," + hashlib.sha256(encode(x)).hexdigest() + "|" + status + "|ok,24\n"
                    )
            full, prefix, _ = inventory(p, where, t, Sample())
            audit, scores, changes = recompute(where, t, full, prefix, [e])
            self.assertEqual((audit[0]["rust_kept"], audit[0]["outside"]), (3, 1))
            self.assertEqual([x["lost_later"] for x in changes], [1, 0, 0, 0])
            self.assertEqual([x["kept"] for x in scores if x["method"] == "both"], [3, 3, 3, 2, 2, 2])
            with self.assertRaises(ValueError):
                list(decode(p, reversed(series)))
            with self.assertRaises(ValueError):
                list(decode(p, series[:-1]))

    def test_unmeasured_does_not_count_as_no_gain(self):
        e, _, _ = example()
        del e.data[1][2]
        r = full_trigger(e, {i: (1, 1) for i in range(3)}, e.flags())
        self.assertEqual((r["complete"], r["common"], r["gain_low"], r["gain_high"]), (0, 2, 0, 1))
