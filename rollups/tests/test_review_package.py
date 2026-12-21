import contextlib
import io
import runpy
import tempfile
import unittest
import zipfile
from pathlib import Path

from records import ROOT

package = runpy.run_path(str(ROOT / "review_package.py"))
filelist = package["INVENTORY"]
header = b"# rollups tree " + b"c" * 40 + b"\n"
data = b"field,cell\nexample,123\n"
item = package["sha"](data).encode() + b"  example.csv\n"


class ReviewCopyTests(unittest.TestCase):
    def check_copy(self, path):
        with contextlib.redirect_stdout(io.StringIO()):
            return package["verify"](path)

    def test_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / filelist).write_bytes(header + item)
            (base / "example.csv").write_bytes(data)
            self.assertEqual(self.check_copy(base), 1)
            (base / "example.csv").write_bytes(b"x")
            with self.assertRaises(ValueError):
                self.check_copy(base)

    def test_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "trial.zip"
            with zipfile.ZipFile(dest, "w") as z:
                z.writestr(filelist, header + item)
                z.writestr("example.csv", data)
            self.assertEqual(self.check_copy(dest), 1)
            with zipfile.ZipFile(dest, "a") as z:
                z.writestr("another.csv", b"")
            with self.assertRaises(ValueError):
                self.check_copy(dest)

    def test_inventory(self):
        for bad in (
            item * 2,
            item.replace(b"example.csv", b"../bad"),
            item.replace(b"example.csv", b"/bad"),
            item.replace(b"example.csv", b"..\\bad"),
        ):
            with self.assertRaises(ValueError):
                package["parse"](header + bad)
