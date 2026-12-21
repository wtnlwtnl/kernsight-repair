import hashlib
import struct
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.extend(str(BASE / name) for name in ("abi", "mechanism"))
from inputs import REPEATS, VALUE_BYTES, sources  # noqa: E402
from queries import FIRST, queries  # noqa: E402

from local import target_check  # noqa: E402


def fixture(event_kind=b"Query"):
    text = b"MMSD\x09\0\0\0" + event_kind + b"\xff" + "test".encode() + b"\xff"
    idx = b"MMSI\x09\0\0\0" + struct.pack("<QQ", 10, 9 + len(event_kind))
    records = b"MMES\x09\0\0\0" + struct.pack("<QQIIII", FIRST + 8, 10, 3, 1, 2, 0) * 3
    parts = [(2, idx), (0, records[:13]), (1, text), (0, records[13:])]
    return b"MMPD\x09\0\0\0" + b"".join(
        struct.pack("<BI", kind, len(payload)) + payload for kind, payload in parts
    )


class ExerciseTests(unittest.TestCase):
    def test_windows_labels(self):
        names = ["_overaligned_stdcall@8", "@overaligned_fastcall@8", "overaligned_vectorcall@@8"]
        for word, n in [("8", 3), ("4", 0)]:
            labels = ["_overaligned", *(x.replace("8", word) for x in names)]
            self.assertEqual(target_check({"observed": labels})["matches"], n)
        self.assertIsNone(target_check(None))

    def test_layout(self):
        self.assertEqual(queries(fixture()), {"test": 3})
        for sample in (b"", fixture()[:-1], fixture(b"Other"), fixture().replace(b"MMES", b"MMSD")):
            with self.assertRaises(ValueError):
                queries(sample)

    def test_generated(self):
        inputs = sources()
        sizes = {len(y) for k, y in inputs.items() if k.startswith("path")}
        self.assertEqual(len(sizes), 1)
        self.assertEqual(len(inputs["plain"]), len(inputs["derive"]))
        for d in [1, 4, 8]:
            vals = inputs[f"path{d}"].decode().split(" = [\n")[-1].splitlines()[:-1]
            self.assertEqual(len(vals), REPEATS)
            self.assertTrue(all(v.count("::") == d - 1 for v in vals))
        self.assertEqual(len(VALUE_BYTES), 4 * REPEATS)
        self.assertEqual(len({hashlib.sha256(v).hexdigest() for v in inputs.values()}), 5)
