"""Check a downloaded review copy, or build one from a committed rollups tree."""

from __future__ import annotations

import argparse
import hashlib
import io
import re
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
INVENTORY = "RELEASE.sha256"
ZIP = "review.zip"
STAMP = (2026, 12, 22, 0, 0, 0)


def safe(name):
    p = PurePosixPath(name)
    if (
        not p.parts
        or ".." in p.parts
        or p.is_absolute()
        or p.as_posix() != name
        or re.search(r"[\x00-\x1f\\:]", name)
    ):
        raise ValueError(f"Not a release path {name!r}")
    return name


def sha(data):
    return hashlib.sha256(data).hexdigest()


def parse(raw):
    first, *items = raw.decode("utf8").splitlines()
    match = re.fullmatch("# rollups tree ([a-f0-9]{40})", first)
    if not match or not items:
        raise ValueError("Invalid inventory")
    rows = {}
    for line in items:
        h, name = line.split("  ", 1)
        if not re.fullmatch("[a-f0-9]{64}", h) or name in rows or name in (INVENTORY, ZIP):
            raise ValueError(f"Unexpected inventory line {line!r}")
        rows[safe(name)] = h
    return match[1], rows


def verify(path):
    if path.is_file():
        with zipfile.ZipFile(path) as z:
            tree, rows = parse(z.read(INVENTORY))
            files = z.namelist()
            if len(files) != len(rows) + 1 or set(files) != set(rows) | {INVENTORY}:
                raise ValueError("Release inventory mismatch")
            bad = [name for name, h in rows.items() if sha(z.read(name)) != h]
    else:
        tree, rows = parse((path / INVENTORY).read_bytes())
        bad = []
        for name, h in rows.items():
            dest = path / name
            if (
                dest.is_symlink()
                or not dest.is_file()
                or not dest.resolve().is_relative_to(path.resolve())
                or sha(dest.read_bytes()) != h
            ):
                bad.append(name)
    if bad:
        raise ValueError(f"{len(bad)} missing or changed files: {bad[:8]}")
    print("Verified", len(rows), "files against release inventory, Git tree", tree)
    return len(rows)


def pack(output):
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new output file")

    def git(*cmd):
        return subprocess.check_output(["git", *cmd], cwd=ROOT)

    # The archive is never an input. Use the latest committed study change
    # so committing the ZIP alone does not recursively change its identity.
    commit = git("log", "-1", "--format=%H", "--", ".", ":!" + ZIP).decode().strip()
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Run inside the study checkout")
    tree = git("rev-parse", commit + ":rollups").decode().strip()
    content = {}
    # An archive from the subdirectory would apply the rollups prefix twice.
    raw = git("-C", str(ROOT.parent), "archive", "--format=tar", tree)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as t:
        for entry in t:
            if entry.isdir() or entry.name == ZIP:
                continue
            if not entry.isfile() or entry.name in content or entry.name == INVENTORY:
                raise ValueError("Unexpected Git entry")
            name = safe(entry.name)
            data = t.extractfile(entry).read()
            if not (ROOT / name).is_file() or (ROOT / name).read_bytes() != data:
                raise ValueError("First commit the release sources " + name)
            content[name] = data
    expected = {
        "README.md",
        "manuscript/main.pdf",
        "manuscript/article.pdf",
        "manuscript/supplement.pdf",
        "index.html",
        "trace.html",
        "read.html",
        "guide/reviewer.pdf",
        "guide/reviewer.html",
        "literature/moz-edges.csv.gz",
        "literature/mozilla.csv",
        "manuscript/editable.zip",
        "reproduce.py",
        "review_package.py",
    }
    if not expected <= content.keys():
        raise ValueError("Missing required files")
    content[INVENTORY] = (
        f"# rollups tree {tree}\n" + "".join(f"{sha(content[n])}  {n}\n" for n in sorted(content))
    ).encode()
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        f = Path(tmp) / ZIP
        with zipfile.ZipFile(f, "w") as z:
            for name in sorted(content):
                i = zipfile.ZipInfo(name, STAMP)
                i.create_system = 3
                i.external_attr = 0o100644 << 16
                z.writestr(i, content[name], compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
        verify(f)
        print("Release source", commit)
        print("Bytes", f.stat().st_size, "SHA-256", sha(f.read_bytes()))
        f.rename(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group()
    g.add_argument(
        "--make", type=Path, help="create a new ZIP from committed sources (Git checkout only)"
    )
    g.add_argument(
        "--check", type=Path, help="verify the given ZIP directly or specify an extraction directory"
    )
    a = p.parse_args()
    if a.make:
        pack(a.make.absolute())
    else:
        folder = a.check if a.check else ROOT if (ROOT / INVENTORY).is_file() else ROOT / ZIP
        if not folder.exists():
            p.error("run in an extracted release or specify --check path/to/review.zip")
        verify(folder)
