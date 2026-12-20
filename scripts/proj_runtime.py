"""Isolate PROJ releases, inspect their plans and validate outputs without changing system libraries."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
from pathlib import Path

import proj_build as build
import proj_database as views


def env(root, number, key):
    folder = root / f"sqlite-amalgamation-{number}"
    data = views.variant(root, key)
    local_home = root / "test_home"
    local_home.mkdir(exist_ok=True)
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": str(local_home),
        "LC_ALL": "C",
        "TZ": "UTC",
        "LD_LIBRARY_PATH": os.pathsep.join([str(folder), str(root / "build/lib")]),
        "PROJ_DATA": str(data),
        "PROJ_SOURCE_DATA": str(root / "src/data"),
        "PROJ_NETWORK": "OFF",
        "PROJ_SKIP_READ_USER_WRITABLE_DIRECTORY": "YES",
    }


def worker(root, number, python, make=False):
    script = Path(views.__file__).resolve()
    args = [python, "-I", script, "--root", root, "--number", number]
    if make:
        args.append("--make")
    return json.loads(subprocess.check_output(args, env=env(root, number, 0)))


def lineage(root):
    before = (root / "parent.sql").read_text()
    after = (root / "src" / views.SCHEMA).read_text()
    if (
        build.digest(root / "parent.sql") != build.BUNDLES["parent.sql"][1]
        or build.digest(root / "src" / views.SCHEMA) != build.PATCHED
    ):
        raise ValueError("The SQL inputs changed")
    for key, sql in views.variants(before, after):
        db = sqlite3.connect(f"file:{views.variant(root, key)}/proj.db?mode=ro", uri=True)
        try:
            for name, text in zip(views.VIEWS, sql, strict=True):
                stored = db.execute(
                    "SELECT sql FROM sqlite_schema WHERE name=?", (name,)
                ).fetchone()
                if stored != (text.rstrip("; \n"),):
                    raise ValueError(f"Wrong definition of {name} at binding {key}")
        finally:
            db.close()
    return {
        "sources": {f: v[1] for f, v in build.BUNDLES.items()},
        "libraries": {
            v: build.digest(root / f"sqlite-amalgamation-{v}/libsqlite3.so") for v in build.ENGINES
        },
        "original": build.digest(root / "build/data/for_tests/proj.db"),
        "databases": [build.digest(views.variant(root, key) / "proj.db") for key in range(16)],
    }


def guard(report, number):
    source = report["review"]["3400000"]["bindings"]["0"]
    current = report["review"][number]["bindings"]
    return {
        key: all(source[name]["rows"] == current[str(key)][name]["rows"] for name in views.VIEWS)
        for key in range(16)
    }


def ordering(report):
    first = report["review"]["3400000"]["bindings"]
    second = report["review"]["3410000"]["bindings"]
    return views.ranking(first, second)


def validate(report):
    if (
        set(report) != {"review", "sources", "libraries", "original", "databases"}
        or report["sources"] != {f: v[1] for f, v in build.BUNDLES.items()}
        or set(report["libraries"]) != set(build.ENGINES)
        or len(set(report["databases"])) != 16
        or set(report["review"]) != set(build.ENGINES)
    ):
        raise ValueError("Changed project release inputs")
    for version, data in report["review"].items():
        if data["sqlite"] != views.NUMBERS[version]:
            raise ValueError("Different worker library")
        bindings = data["bindings"]
        if set(bindings) != {str(i) for i in range(16)}:
            raise ValueError("Expected the complete factorial")
        for case in bindings.values():
            if set(case) != set(views.VIEWS):
                raise ValueError("Missing view")
            for row in case.values():
                if (
                    not row["plan"]
                    or not row["rows"][0]
                    or row["rows"][1] <= 0
                    or len(row["rows"][2]) != 64
                ):
                    raise ValueError("Missing query plan or row check")
        if not guard(report, version)[0]:
            raise ValueError(f"Parent outputs changed on {version}")
    ordering(report)


def prepare(root, python):
    build.inputs(root, False)
    for number in build.ENGINES:
        link = root / f"sqlite-amalgamation-{number}/libsqlite3.so.0"
        if not link.is_symlink():
            link.symlink_to("libsqlite3.so")
        if link.resolve() != link.with_suffix("").resolve():
            raise ValueError("Unexpected library")
    if not (root / "bindings").exists():
        worker(root, "3400000", python, True)
    review = {}
    for number in build.ENGINES:
        review[number] = worker(root, number, python)
        print(number, "completed row and plan checks", flush=True)
    result = {**lineage(root), "review": review}
    validate(result)
    return result


def binary(root):
    return root / "build/bin/proj_test_cpp_api"


def linkage(root):
    release = {}
    for v in build.ENGINES:
        data = subprocess.check_output(["ldd", binary(root)], text=True, env=env(root, v, 0))
        linked = {
            key: Path(line.split("=>")[1].split()[0]).resolve()
            for key in ("libsqlite3.so", "libproj.so", "libtiff.so")
            for line in data.splitlines()
            if line.strip().startswith(key) and "=>" in line
        }
        if (
            linked.get("libsqlite3.so") != root / f"sqlite-amalgamation-{v}/libsqlite3.so"
            or linked.get("libproj.so", root).parent != root / "build/lib"
            or "libtiff.so" not in linked
        ):
            raise RuntimeError("Incorrect linkage")
        release[v] = {k: build.digest(path) for k, path in linked.items()}
    return release


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("runs/proj-env"))
    cli.add_argument("--out", type=Path, default=Path("runs/proj"))
    cli.add_argument(
        "--python", default="/usr/bin/python3", help="Interpreter dynamically linked to SQLite"
    )
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    log = args.out / "guard.json"
    if args.verify:
        evidence = json.loads(log.read_text())
        validate(evidence)
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        if log.exists():
            raise FileExistsError(log)
        evidence = prepare(args.root.resolve(), args.python)
        with log.open("x") as f:
            json.dump(evidence, f, indent=2)
            f.write("\n")
    print("Lost lookups and ordering", ordering(evidence))
    for number in build.ENGINES:
        print(number, "matched", sum(guard(evidence, number).values()), "of 16")
