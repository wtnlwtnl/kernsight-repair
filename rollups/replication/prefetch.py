"""Optional prefetch for locked benchmark dependencies behind a proxy.

Use a trusted local compiler only for Cargo's target detection. The measured
compiler in runner.py is always the pinned per-revision CI build.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from runner import HERE, TARGET, call, digest, setup

from records import check


def prefetch(lab, rustc):
    hashes = setup(lab)
    check(hashes == json.loads((HERE / "inputs.json").read_bytes()), "benchmark snapshot")
    locked(lab, rustc, hashes)


def locked(lab, rustc, hashes):
    env = dict(
        PATH="/usr/bin:/bin",
        HOME=str(lab / "home"),
        TMPDIR=str(lab / "tmp"),
        CARGO_HOME=str(lab / "cargo"),
        CARGO_HTTP_MULTIPLEXING="false",
        RUSTC=str(rustc),
        LC_ALL="C",
        TZ="UTC",
    )
    for k in (
        "https_proxy",
        "http_proxy",
        "no_proxy",
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "NO_PROXY",
        "CARGO_HTTP_CAINFO",
        "SSL_CERT_FILE",
    ):
        if k in os.environ:
            env[k] = os.environ[k]
    for name, key in hashes.items():
        print("fetching", name, flush=True)
        project = lab / "benchmarks" / name
        call([lab / "cargo-bin/bin/cargo", "fetch", "--locked", "--target", TARGET], project, env)
        check(digest(project) == key, "fetch changed source")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("rustc", type=Path)
    args = p.parse_args()
    prefetch(args.lab.resolve(), args.rustc.resolve())
