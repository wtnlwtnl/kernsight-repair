import unittest
from itertools import product

from scaling_inputs import ANSWER, BINARY, LIBRARY, SIZES, VGCMD, consumer, library, sequence, sha
from scaling_results import Interval, compare, score_cell, triplet, verify_lock


class LaterVersion(unittest.TestCase):
    def test_prebuilt_library_only_differs_by_unmangled_directive(self):
        self.assertEqual(len(verify_lock()["fixed"]["cells"]), 9)
        for n in SIZES[1:]:
            named = library("named", n)
            self.assertEqual(named.count(b"#[no_mangle]"), n)
            self.assertEqual(named.replace(b"#[no_mangle]\n", b""), library("ordinary", n))
        with self.assertRaises(ValueError):
            library("ordinary", 0)

    def test_workload_and_cpu_pairing(self):
        batches = list(sequence())
        self.assertEqual(len(batches), 18)
        self.assertEqual(sum(o[0] == "base" for _, _, o in batches), 9)
        self.assertEqual({r["slot"] for r, _, _ in batches if r["amount"] in (0, 4096)}, {0})
        for _, _, ordered in batches:
            self.assertEqual(ordered.count("base"), 3)
            self.assertEqual(ordered.count("shared"), 3)
            self.assertEqual(ordered, ordered[:2] + ordered[1::-1] + ordered[:2])

    def test_extrema_include_every_combination(self):
        observations = [(40, 120, 110), (150, 111, 90), (4, 5, 4), (17, 18, 19)]
        a, b, c, d = map(triplet, observations)
        differences = [i - j - k + m for i, j, k, m in product(*observations)]
        self.assertEqual(
            (a - b) - (c - d), Interval(min(differences), 110 - 111 - 4 + 18, max(differences))
        )
        with self.assertRaises(ValueError):
            triplet([1, True, 3])

    def test_primary_and_object_contrast(self):
        bucket = {
            (arm, n, k): Interval(6, 7, 8)
            for arm in ("empty", "named", "ordinary")
            for n in SIZES
            for k in ("link", "obj")
        }
        bucket["named", 4096, "link"] = Interval(24, 25, 26)
        bucket["named", 4096, "obj"] = Interval(9, 9, 9)

        def chosen():
            return [
                r for r in compare(bucket) if r["n"] == 4096 and r["contrast"] == "named vs ordinary"
            ]

        self.assertEqual(
            [(r["low"], r["mid"], r["high"]) for r in chosen()],
            [(16, 18, 20), (1, 2, 3), (13, 16, 19)],
        )
        bucket["ordinary", 4096, "obj"] = None
        self.assertEqual([r["available"] for r in chosen()], [1, 0, 0])

    def test_failed_run_cannot_supply_a_contrast(self):
        cell, cmd, order = next(sequence())

        def success(label):
            h = sha(b"")
            return dict(
                version=label,
                started="a",
                ended="z",
                status=0,
                stdout=h,
                stderr=h,
                bytes=2,
                product=h,
                execution=dict(status=0, stdout=sha(ANSWER), stderr=h),
                accepted=True,
            )

        counts = dict(
            crate="Executable",
            lto="No",
            before_export=6,
            before_link=6,
            after=6,
            shared=1,
            exports=1,
            links=2,
            different_names=0,
        )
        data = [dict(**success("checked"), rows=[counts])] + [
            dict(**success(label), instructions=200 if label == "base" else 101) for label in order
        ]
        sample = dict(
            cell=cell,
            mode=cmd,
            builds={},
            cpu=1,
            library=LIBRARY,
            argv=consumer(cmd),
            collector=VGCMD,
            rlib=sha(b"one"),
            main=sha(BINARY),
            runs=data,
        )

        def score():
            return score_cell(cell, cmd, order, sample, {})[-1]

        self.assertEqual(score(), Interval(99, 99, 99))
        data[-1] = dict(version=order[-1], status="timeout", stderr=sha(b""))
        self.assertIsNone(score())
        data[-1]["instructions"] = 101
        with self.assertRaises(ValueError):
            score()
