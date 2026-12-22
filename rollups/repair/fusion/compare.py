"""Run the same source through two collectors in one untimed process per invocation."""

from __future__ import annotations

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from fusion_cases import cases, digest, parse


def probe(root, frozen, env, *, preview=False):
    rustc = frozen / "bin/rustc"
    for name, content, args in cases():
        with TemporaryDirectory(dir=root) as tmp:
            cwd = Path(tmp)
            (cwd / args[-1]).write_bytes(content)
            log = cwd / "counts"
            p = subprocess.run(
                [rustc, *args],
                cwd=cwd,
                env=dict(env, KS_COMPARE_SYMBOLS=str(log)),
                capture_output=True,
                stdin=subprocess.DEVNULL,
                timeout=360,
            )
            records = [parse(line) for line in log.read_text().splitlines()] if log.is_file() else []
            if preview or p.returncode:
                print(
                    name,
                    p.returncode,
                    p.stderr.decode(errors="replace")[-740:] if p.returncode else "",
                    sorted(f.name for f in cwd.iterdir()) if preview else "",
                    flush=True,
                )
            yield dict(
                name=name,
                sha256=digest(content),
                args=args,
                status=p.returncode,
                stderr=digest(p.stderr),
                records=records,
            )
