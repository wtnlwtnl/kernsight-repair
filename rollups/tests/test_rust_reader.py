import unittest

import msgpack

from records import DIMS, X86
from rust_reader import decode, report, roster, summaries

PARENT, END, OTHER = ("a" * 40, "b" * 40, "c" * 40)


def post(n, body, user="rust-timer"):
    return {"body": body, "id": n, "created_at": "2026-12-21", "user": {"login": user}}


def case():
    row = dict(zip(DIMS, ["q", "opt", "full", X86, "llvm", "1"], strict=True))
    row["comparison"] = dict(statistics=[100, 120], is_relevant=True)
    return dict(
        a=dict(commit=PARENT),
        b=dict(commit=END, type="try", pr=12),
        is_contiguous=True,
        compile_benchmark_metadata=[dict(name="q", category="primary")],
        compile_comparisons=[row],
    )


class ReaderTests(unittest.TestCase):
    def test_roster_and_provenance(self):
        self.assertEqual(roster(" - rust-lang/rust#12\nFailed merges\n - #90"), [12])
        with self.assertRaises(ValueError):
            roster(" - #12\n - #12")
        table = f"Perf builds for each rolled up PR\n*parent commit*: [p](https://github.com/rust-lang/rust/commit/{PARENT})\n| #12 |code|`{END}`|"
        result = f"""<!-- rust-timer:triage-body-start-pr-12 -->
### [Instruction count](https://perf.rust-lang.org/compare.html?start={PARENT}&end={END}&stat=instructions:u)
This perf run didn't have relevant results for this metric.
<!-- rust-timer:triage-body-end-pr-12 -->"""

        def value(*replies):
            return summaries(PARENT, [12], [post(5, table, "rust-bors[bot]"), *replies])[0]

        self.assertIsNone(value(post(6, result, "other"))["primary"])
        self.assertIsNone(value(post(6, result.replace(END, OTHER)))["primary"])
        self.assertEqual(value(post(6, result))["primary"], 0)
        self.assertIsNone(value(post(6, result), post(7, result))["primary"])
        with self.assertRaises(ValueError):
            value(post(6, table.replace(END, OTHER)))

    def test_decode_rejects_wrong_build_or_keys(self):
        def read(doc):
            return decode(msgpack.packb(doc), 12, PARENT, END, False)

        d = case()
        self.assertEqual(list(read(d).values()), [("primary", 100, True)])
        for invalid in (
            dict(a=dict(commit=OTHER)),
            dict(b=dict(commit=END, type="master", pr=12)),
            dict(is_contiguous=False),
            dict(compile_comparisons=d["compile_comparisons"] * 2),
        ):
            with self.assertRaises(ValueError):
                read(d | invalid)
        d["compile_comparisons"][0]["comparison"]["statistics"] = [100, 80]
        self.assertEqual(list(read(d).values()), [("primary", 100, False)])

    def test_opens_only_needed_details(self):
        whole = {k: ("primary", 100, True) for k in ("a", "b", "c")}
        headers = [dict(member=m, version=str(m), primary=1, secondary=0) for m in (4, 2, 3)]
        calls = []

        def lookup(m, v):
            self.assertEqual(str(m), v)
            calls.append(m)
            return {k: (a, b, k == {4: "a", 2: "b", 3: "c"}[m]) for k, (a, b, _) in whole.items()}

        def run(budget, load=lookup):
            return report(whole, headers, load, "gain", "verified", budget)

        self.assertEqual(run(0)["visited"], [])
        out = run(3)
        self.assertEqual(calls, [4, 2])
        self.assertTrue(out["advice"]["stop"])
        self.assertNotIn("matches", out["state"]["rows"][-1])
        missing = run(3, lambda m, v: {})
        self.assertFalse(missing["advice"]["stop"])
        self.assertTrue(missing["problem"])
        self.assertEqual(missing["visited"], [])
        wrong = run(3, lambda m, v: whole | {"c": ("primary", 99, True)})
        self.assertTrue(wrong["problem"])
        self.assertEqual(wrong["visited"], [])
