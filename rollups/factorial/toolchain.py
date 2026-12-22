"""Prepare a study's verified Rust sources, stage zero compiler and LLVM dependencies."""

from __future__ import annotations

import re
import subprocess

from assets import TARGET

from records import ROOT, check


def extract_pinned(lab, resources, marker):
    """Use only after checking the archive digests and private working directory."""
    if not (lab / "prepared").is_file():
        for item, directory, strip, suffix in [
            ("src.tgz", "source", 1, []),
            ("backtrace.tgz", "source/library/backtrace", 1, []),
            ("llvm.tar.xz", "llvm", 2, ["rust-dev-nightly-" + TARGET + "/rust-dev"]),
        ]:
            dest = lab / directory
            dest.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                ["tar", "-xf", lab / item, "--strip-components=" + str(strip), "-C", dest, *suffix],
                check=True,
            )
        ld = lab / "llvm/bin/ld.lld"
        if not ld.exists():
            ld.symlink_to("lld")
        version = resources["rustc.tar.xz"]["url"].split("/")[-2]
        check(re.fullmatch(r"2026-\d\d-\d\d", version), "invalid bootstrap date")
        cache = lab / "source/build/cache" / version
        cache.mkdir(exist_ok=True, parents=True)
        for tool in ("cargo", "rustc", "rust-std"):
            f = cache / (tool + "-beta-" + TARGET + ".tar.xz")
            if not f.exists():
                f.symlink_to(lab / (tool + ".tar.xz"))
        subprocess.run(["dpkg-deb", "-x", lab / "valgrind.deb", lab / "vg"], check=True)
        (lab / "prepared").write_text(marker)
    template = (ROOT / "factorial/boot.toml.in").read_text().replace("@LAB@", str(lab))
    config = lab / "source/bootstrap.toml"
    if not config.exists():
        config.write_text(template)
    check(config.read_text() == template, "modified compiler options")
