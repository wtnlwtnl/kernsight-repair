import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import msgpack

from field_check import audit, title_changes
from field_reader import details
from records import DIMS, X86

P, W, A, B = ("".join([c] * 40) for c in "abcd")


class IndexingCheck(unittest.TestCase):
    def test_preserve_the_original_and_report_both_directions(self):
        search = dict(term="rollup", ids=[1, 2], fetched="2026-12-22T00:00:12Z")
        later = dict(
            search, ids=[2, 3, 4], rollups=[2, 3], fetched="2026-12-22T06:00:03Z", sha256="e" * 64
        )
        base = dict(day="2026-12-21", searches=[search])
        repeat = dict(day=base["day"], searches=[later])
        self.assertEqual(title_changes(base, repeat), [dict(term="rollup", new=[3], lost=[1])])
        self.assertEqual(search["ids"], [1, 2])
        for kw in (dict(fetched="2026-12-22T05:59:59Z"), dict(rollups=[1, 2, 3]), dict(term="other")):
            with self.assertRaises(ValueError):
                title_changes(base, dict(repeat, searches=[later | kw]))


class Example:
    offline = False

    def __init__(self, root, mode):
        self.root = root
        self.mode = mode
        self.calls = []

    def request(self, path, github=None, params=None, perf=None):
        self.calls.append(github or perf["end"])
        if github:
            if "/pulls/" in github:
                reply = dict(
                    number=99,
                    merged=True,
                    title="Rollup of 2 pull requests",
                    merge_commit_sha=W,
                    body=" - #1\n - #2",
                    comments=1,
                )
            elif "/commits/" in github:
                reply = dict(sha=W, parents=[dict(sha=P)])
            else:
                text = f"Perf builds for each rolled up PR\n*parent commit*: [p](https://github.com/rust-lang/rust/commit/{P})\n| #1 |code|\x60{A}\x60|\n| #2 |code|\x60{B}\x60|"
                reply = [
                    dict(
                        body=text if self.mode != "pending" else "",
                        user=dict(login="rust-timer"),
                        id=14,
                        created_at="2026-12-21",
                    )
                ]
            raw = json.dumps(reply).encode()
        else:
            v = perf["end"]
            if self.mode == "missing" and v == B or self.mode == "blocked" and v == A:
                raise OSError("unpublished")
            row = dict(zip(DIMS, ["bench", "opt", "full", X86, "llvm", "1"], strict=True))
            row["comparison"] = dict(statistics=[100, 120], is_relevant=self.mode != "unflagged")
            doc = dict(
                a=dict(commit=P),
                b=dict(commit=v, pr={W: 99, A: 1, B: 2}[v], type="master" if v == W else "try"),
                is_contiguous=True,
                compile_benchmark_metadata=[dict(name="bench", category="primary")],
                compile_comparisons=[row],
            )
            if self.mode == "blocked":
                doc["compile_comparisons"].append(dict(row, profile="debug"))
            raw = msgpack.packb(doc)
        return raw, dict(fetched="2026-12-22T00:06:32Z", sha256=hashlib.sha256(raw).hexdigest())


class FieldTests(unittest.TestCase):
    def probe(self, mode):
        with tempfile.TemporaryDirectory() as d:
            reader = Example(Path(d), mode)
            reply = details(reader, 99, 2)
            return reader, reply

    def test_fixed_before_validation(self):
        client, r = self.probe("complete")
        self.assertEqual(r["status"], "decided")
        self.assertFalse(r["read"]["advice"]["additional_exists"])
        self.assertEqual(r["read"]["visited"], [])
        self.assertEqual(client.calls[3:], [W, A, B])
        self.assertEqual([c["phase"] for c in r["requests"]], ["decision"] * 4 + ["audit"] * 2)

    def test_blind_replay(self):
        for mode in ("complete", "missing"):
            with self.subTest(mode=mode):
                _, doc = self.probe(mode)
                # With one flag no missing completion can change the answer.
                row = audit(json.loads(json.dumps(doc)))
                self.assertEqual((row["low"], row["high"], row["check"]), (0, 0, "forced"))
                self.assertEqual(row["missing_cells"], int(mode == "missing"))
                doc["requests"][-1]["phase"] = "decision"
                with self.assertRaisesRegex(ValueError, "request order"):
                    audit(doc)

    def test_changed_advice(self):
        _, doc = self.probe("complete")
        doc["read"]["advice"]["additional_exists"] = True
        with self.assertRaisesRegex(ValueError, "differs"):
            audit(doc)

    def test_unobserved_in_audit(self):
        _, r = self.probe("missing")
        self.assertEqual(r["status"], "decided")
        self.assertEqual(len(r["audit"][1]["unknown"]), 1)
        self.assertNotIn("unpublished", json.dumps(r))

    def test_failures_are_visible(self):
        for mode, status in (
            ("pending", "no_table"),
            ("blocked", "blocked"),
            ("unflagged", "no_increase"),
        ):
            with self.subTest(mode=mode):
                _, r = self.probe(mode)
                self.assertEqual(r["status"], status)
                self.assertTrue(all(c["phase"] == "decision" for c in r["requests"]))
