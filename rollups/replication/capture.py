#!/usr/bin/env python3
"""Local Cargo shim. Capture only the final process and replay it outside Cargo."""

import json
import os
import sys
from pathlib import Path


def main():
    compiler = Path(sys.argv[0]).stem
    if compiler not in ("rustc", "rustdoc"):
        raise ValueError(compiler)
    real = Path(os.environ["KS_REAL"]) / compiler
    args = sys.argv[1:]
    if "--record-ks-invocation" in args:
        args.remove("--record-ks-invocation")
        args += ["-Zthreads=1", "-Adeprecated", "-Aunknown-lints", "-Zincremental-verify-ich"]
        # Cargo is launched with a fresh explicit environment. These few
        # paths and the current process environment are private scratch data.
        with Path(os.environ["KS_CAPTURE"]).open("x") as f:
            json.dump(
                dict(
                    cwd=str(Path.cwd()),
                    args=args,
                    tool=compiler,
                    env={
                        k: v
                        for k, v in os.environ.items()
                        if k not in ("MAKEFLAGS", "CARGO_MAKEFLAGS", "MFLAGS")
                    },
                ),
                f,
            )
    os.execv(real, [str(real), *args])


if __name__ == "__main__":
    main()
