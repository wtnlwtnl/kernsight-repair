"""Size and digest of every executable section in selected Rust CI binaries."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path

from records import check


def read_sections(binary):
    result = subprocess.run(
        ["readelf", "--wide", "--section-headers", binary],
        check=True,
        capture_output=True,
        text=True,
        env={"PATH": os.defpath, "LC_ALL": "C"},
    )
    lines = {}
    with binary.open("rb") as stream:
        for s in result.stdout.splitlines():
            fields = re.search(
                r"^\s*\[\s*\d+\]\s+(\S+)\s+PROGBITS\s+[\da-f]+\s+([\da-f]+)\s+([\da-f]+)\s+\S+\s+(\S+)",
                s,
            )
            if not fields or "X" not in fields[4] or "A" not in fields[4]:
                continue
            name = fields[1]
            offset, size = int(fields[2], 16), int(fields[3], 16)
            check(name not in lines and size > 0, "repeated or empty section")
            stream.seek(offset)
            data = stream.read(size)
            check(len(data) == size, "truncated section")
            lines[name] = {"offset": offset, "size": size, "sha256": hashlib.sha256(data).hexdigest()}
    check(".text" in lines, "no text")
    with binary.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(name=binary.name, sha256=sha, bytes=binary.stat().st_size, sections=lines)


def record(files):
    def selected(path):
        lib = path / "lib"
        (driver,) = lib.glob("librustc_driver-*.so")
        (llvm,) = lib.glob("libLLVM.so.*")
        return dict(
            rustc=read_sections(path / "bin/rustc"),
            driver=read_sections(driver),
            llvm=read_sections(llvm),
        )

    return {k: selected(Path(v)) for k, v in files.items()}
