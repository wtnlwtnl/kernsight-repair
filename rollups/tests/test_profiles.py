import unittest

from profile_results import X86, compare_counts, validate


def trace():
    return dict(
        query=dict(
            commit="0" * 40,
            base_commit=None,
            benchmark="helloworld",
            profile="debug",
            scenario="full",
            backend="llvm",
            target=X86,
            frontend_threads="1",
        ),
        sha256="a" * 64,
        labels=101,
        status=200,
        counts=dict(basic=dict(hits=5, misses=15, calls=16), raw=None),
    )


class ProfileTest(unittest.TestCase):
    def test_absent_queried_and_absent_profile_distinct(self):
        a = trace()
        missing = dict(a, labels=None, status=500, counts=None)
        validate(missing, "0" * 40, "debug")
        t = compare_counts(a, missing)
        self.assertEqual((t["raw_state0"], t["raw_state1"]), ("unlisted", "missing"))
        self.assertIsNone(t["raw_misses_delta"])
        self.assertIsNone(t["basic_hits_delta"])
        self.assertEqual(t["basic_misses0"], 15)

    def test_one_query_per_present_label(self):
        a, b = trace(), trace()
        b["counts"]["basic"].update(misses=0, hits=12, calls=0)
        validate(b, "0" * 40, "debug")
        t = compare_counts(a, b)
        self.assertEqual(
            (t["basic_misses_delta"], t["basic_hits_delta"], t["basic_calls_delta"]), (-15, 7, -16)
        )

    def test_incorrect_key_or_value_fails(self):
        for sha, p in [("0" * 39 + "1", "debug"), ("0" * 40, "opt")]:
            with self.assertRaises(ValueError):
                validate(trace(), sha, p)
        a = trace()
        a["counts"]["basic"]["hits"] = -1
        with self.assertRaises(ValueError):
            validate(a, "0" * 40, "debug")

    def test_http_bodies_reproduce_every_retained_count(self):
        import json
        from pathlib import Path

        from profile_fetch import verify

        root = Path(__file__).resolve().parents[1] / "abi"
        data = json.loads((root / "profiles.json").read_bytes())
        verify((root / "responses.msgpack.gz").read_bytes(), data)
        self.assertEqual(len(data["profiles"]), 27)
        self.assertEqual(sum(x["status"] == 200 for x in data["profiles"]), 24)
