"""Build the historical PROJ regression suite locally with four interchangeable engines."""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import tarfile
import zipfile
from pathlib import Path

import requests

PARENT = "b302ae7dc1f8be5d7530e00fa6c40706756e5a6b"
PATCH = "d76b48e700d56fab2ff0480d952c174a4108c8c4"
SCHEMA = "data/sql/proj_db_table_defs.sql"
PATCHED = "69b40c7caa2db26ed78e5ab62813247455d7be5f30af45b723f9342ece59d745"
BUNDLES = {
    "source.tar.gz": (
        f"https://codeload.github.com/OSGeo/PROJ/tar.gz/{PATCH}",
        "e54204adc8bd6ebe3a3d09a73daef497c0d5563fcefb4aa054d63f530c92f109",
    ),
    "parent.sql": (
        f"https://raw.githubusercontent.com/OSGeo/PROJ/{PARENT}/{SCHEMA}",
        "6355ace62e6fc458f88869c52993e744f1d486dbce365c967b4ebd890ebe32fe",
    ),
    "gtest.zip": (
        "https://codeload.github.com/google/googletest/zip/refs/tags/release-1.11.0",
        "353571c2440176ded91c2de6d6cd88ddd41401d14692ec1f99e35d013feda55a",
    ),
}
ENGINES = {
    "3400000": "7c23eb51409315738c930a222cf7cd41518ae5823c41e60a81b93a07070ef22a",
    "3410000": "146ce189b67fdbefbf2d72cdc81e198d07ff643614cc9102e9bf063255e8e7e1",
    "3410200": "01df06a84803c1ab4d62c64e995b151b2dbcf5dbc93bbc5eee213cb18225d987",
    "3420000": "1cc824d0f5e675829fa37018318fda833ea56f7e9de2b41eddd9f7643b5ec29e",
}
for number, sha in ENGINES.items():
    year = 2022 if number == "3400000" else 2023
    BUNDLES[number + ".zip"] = (f"https://sqlite.org/{year}/sqlite-amalgamation-{number}.zip", sha)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inputs(root, download):
    for name, (url, sha) in BUNDLES.items():
        path = root / name
        if not path.exists() and download:
            response = requests.get(url, timeout=120)
            response.raise_for_status()
            if hashlib.sha256(response.content).hexdigest() != sha:
                raise ValueError(f"Unexpected payload for {name}")
            with path.open("xb") as f:
                f.write(response.content)
        if digest(path) != sha:
            raise ValueError(f"Modified input {name}")


def unpack(root):
    if not (root / "src").exists():
        with tarfile.open(root / "source.tar.gz") as f:
            f.extractall(root, filter="data")
        (root / f"PROJ-{PATCH}").rename(root / "src")
    if digest(root / "src" / SCHEMA) != PATCHED:
        raise ValueError("Mismatched historical fix")
    with zipfile.ZipFile(root / "gtest.zip") as f:
        f.extractall(root)
    for number in ENGINES:
        with zipfile.ZipFile(root / f"{number}.zip") as f:
            f.extractall(root)


def build(root, jobs, tiff_include=None, tiff_library=None):
    def run(*cmd):
        subprocess.run([str(c) for c in cmd], cwd=root, check=True)

    for number in ENGINES:
        folder = root / ("sqlite-amalgamation-" + number)
        library = folder / "libsqlite3.so"
        run(
            "gcc",
            "-O2",
            "-shared",
            "-fPIC",
            "-Wl,-soname,libsqlite3.so",
            "-o",
            library,
            folder / "sqlite3.c",
            "-lpthread",
            "-ldl",
            "-lm",
        )
    sql = root / "sqlite-amalgamation-3400000"
    run(
        "gcc",
        "-O2",
        "-o",
        sql / "sqlite3",
        sql / "shell.c",
        "-L" + str(sql),
        "-Wl,-rpath,$ORIGIN",
        "-lsqlite3",
        "-lpthread",
        "-ldl",
        "-lm",
    )
    flags = ("-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release")
    run(
        "cmake",
        "-S",
        "googletest-release-1.11.0",
        "-B",
        "gbuild",
        *flags,
        "-DBUILD_GMOCK=OFF",
        f"-DCMAKE_INSTALL_PREFIX={root}/gtest",
    )
    run("cmake", "--build", "gbuild", "-j", jobs, "--target", "install")
    run(
        "cmake",
        "-S",
        "src",
        "-B",
        "build",
        *flags,
        "-DENABLE_TIFF=ON",
        *([f"-DTIFF_INCLUDE_DIR={tiff_include.resolve()}"] if tiff_include else []),
        *([f"-DTIFF_LIBRARY_RELEASE={tiff_library.absolute()}"] if tiff_library else []),
        "-DENABLE_CURL=OFF",
        "-DBUILD_APPS=OFF",
        "-DBUILD_TESTING=ON",
        "-DUSE_EXTERNAL_GTEST=ON",
        f"-DCMAKE_PREFIX_PATH={root}/gtest",
        f"-DSQLITE3_INCLUDE_DIR={sql}",
        f"-DSQLITE3_LIBRARY={sql}/libsqlite3.so",
        f"-DEXE_SQLITE3={sql}/sqlite3",
    )
    run(
        "cmake", "--build", "build", "-j", jobs, "--target", "generate_proj_db", "proj_test_cpp_api"
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("runs/proj-env"))
    cli.add_argument("--jobs", type=int, default=1)
    cli.add_argument("--offline", action="store_true")
    cli.add_argument("--tiff-include", type=Path, help="Optional path to TIFF headers")
    cli.add_argument("--tiff-library", type=Path, help="Optional path to libtiff.so")
    args = cli.parse_args()
    if args.jobs < 1 or args.jobs > len(os.sched_getaffinity(0)):
        cli.error("Choose a positive number of workers within the assigned CPUs")
    args.root.mkdir(parents=True, exist_ok=True)
    inputs(args.root, not args.offline)
    unpack(args.root)
    build(args.root.resolve(), args.jobs, args.tiff_include, args.tiff_library)
