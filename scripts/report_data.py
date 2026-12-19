"""Pinned checkout inputs for the case series in docs/reports.md."""

from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tarfile
import tempfile
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path, PurePosixPath

from package_data import obtain
from replay_history import choose, panel

from kernsight import source_edits as se

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "manifests/reports.json"
SIDE = ("previous", "installed")


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def config():
    return json.loads(PLAN.read_text())


def schedule():
    plan = config()
    rng = random.Random(plan["seed"])
    samples = list(plan["cases"])
    rng.shuffle(samples)
    for c in samples:
        yield c, rng.getrandbits(52)


def files(data, fetch=False):
    source = config()
    if digest((ROOT / "manifests/diff-input.json").read_bytes()) != source["diff_graph_sha256"]:
        raise ValueError("Altered arithmetic input")
    obtain(data / "sum.py", source["benchmark"], source["sum_sha256"], fetch)
    for c in source["cases"]:
        for role in SIDE:
            name = c[role]
            url = f"https://codeload.github.com/{c['project']}/tar.gz/{name}"
            obtain(data / (name + ".tar.gz"), url, c[role + "_sha256"], fetch)


def env(root, name):
    return root / name / "bin/python"


def check_env(root):
    for name, version in config()["python"].items():
        python = env(root, name)
        lock = (ROOT / "manifests/report-env" / (name + ".txt")).read_text()
        check = """import importlib.metadata as md, json, platform, sys
for key,expected in json.loads(sys.argv[1]).items():
    if md.version(key) != expected: raise ValueError(key)
print(platform.python_version())
"""
        req = dict(line.split("==") for line in lock.splitlines() if line)
        actual = subprocess.check_output(
            [python, "-I", "-B", "-c", check, json.dumps(req)], text=True
        ).strip()
        if actual != version:
            raise ValueError(f"Interpreter mismatch for {name}, need {version}")


def extract(src, c, role, dest):
    slug = c["project"].split("/")[1]
    expected = f"{slug}-{c[role]}"
    with tarfile.open(src, "r|gz") as f:
        for m in f:
            if not m.isfile():
                continue
            parts = PurePosixPath(m.name).parts
            if not parts or parts[0] != expected or ".." in parts or "\\" in m.name:
                raise ValueError("Unexpected archive path")
            rel = parts[1:]
            if slug == "pytest":
                if (
                    len(rel) < 2
                    or rel[0] != "src"
                    or rel[1] not in ("pytest.py", "pytest", "_pytest")
                ):
                    continue
                rel = rel[1:]
            elif not rel or rel[0] != slug:
                continue
            if c["name"] == "sum" and rel == ("sympy", "parsing", "ast_parser_python25.py"):
                continue
            if m.size > 50 << 20:
                raise ValueError("Oversized source file")
            path = dest.joinpath(*rel)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as g:
                shutil.copyfileobj(f.extractfile(m), g)
    if not (dest / ("_pytest" if slug == "pytest" else slug) / "__init__.py").is_file():
        raise ValueError("No package in archive")


def convert_legacy(dirs):
    """Upstream 2013 Python 3 build step. Ignore the bundled, dual-version mpmath."""
    files = {}
    for role in SIDE:
        root = dirs[role]
        for path in sorted((root / "sympy").rglob("*.py")):
            relative = path.relative_to(root)
            if "mpmath" in relative.parts:
                continue
            files.setdefault((relative, digest(path.read_bytes())), []).append(path)
    command = [sys.executable, "-I", "-B", "-m", "lib2to3", "-w", "-n", "--no-diffs"]
    # Compile each shared source only once with its own package context.
    paths = [str(group[0]) for group in files.values()]
    for start in range(0, len(paths), 400):
        result = subprocess.run(
            command + paths[start : start + 400], stderr=subprocess.PIPE, text=True, check=False
        )
        if result.returncode:
            raise RuntimeError(result.stderr[-1250:])
    for copies in files.values():
        for other in copies[1:]:
            other.write_bytes(copies[0].read_bytes())


@contextmanager
def trees(data, c):
    with tempfile.TemporaryDirectory() as folder:
        dirs = {k: Path(folder) / k for k in (*SIDE, "focus", "rest")}
        for role in SIDE:
            extract(data / (c[role] + ".tar.gz"), c, role, dirs[role])
        if c["name"] == "sum":
            convert_legacy(dirs)
        yield dirs


def production(root):
    return {
        p.relative_to(root).as_posix(): p
        for p in root.rglob("*.py")
        if not {"tests", "testing", "benchmarks"}.intersection(p.relative_to(root).parts[:-1])
    }


def changes(old, new):
    a, b = production(old), production(new)
    info = {}
    for k in sorted(set(a) | set(b)):
        x, y = (t[k].read_bytes() if k in t else b"" for t in (a, b))
        if x == y:
            continue
        s, t = x.splitlines(), y.splitlines()
        matcher = difflib.SequenceMatcher(a=s, b=t, autojunk=False)
        equal = sum(z.size for z in matcher.get_matching_blocks())
        info[k] = {
            "lines": len(s) + len(t) - 2 * equal,
            "both": k in a and k in b,
            "syntax": k not in a or k not in b or ast.dump(ast.parse(x)) != ast.dump(ast.parse(y)),
            "old": digest(x),
            "new": digest(y),
        }
    return info


def inventory(dirs, c):
    before, after = dirs["previous"], dirs["installed"]
    changed = changes(before, after)
    defs = []
    for name, key, a, b in se.differences(before, after, changed):
        defs.append(
            {
                "path": name,
                "symbol": key,
                "name": b.name,
                "start": b.start,
                "old": None if a is None else a.start,
                "compatible": a is not None and a.signature == b.signature,
            }
        )
    checks = (
        panel(before, after)
        if c["project"] == "sympy/sympy"
        else {"used": ["check_" + c["name"]], "excluded": []}
    )
    return {"changed": changed, "definitions": defs, "panel": checks}


def locate(info, profiles):
    if any("failure" in v for v in profiles.values()):
        return None
    hit = choose(
        info["definitions"], {"before": profiles["previous"], "after": profiles["installed"]}
    )
    if hit:
        return asdict(hit)

    def totals(role):
        out = {}
        for path, _, name, _, seconds in profiles[role]["frames"]:
            out[path, name] = out.get((path, name), 0) + seconds
        return out

    old, new = map(totals, SIDE)
    scores = [
        (old.get(k, 0) - v, k)
        for k, v in new.items()
        if info["changed"].get(k[0], {}).get("both") and v > old.get(k, 0)
    ]
    if not scores:
        return None
    _, k = min(scores)
    return asdict(se.Candidate(k[0], "", 0, old.get(k, 0), new[k], False))


def split(dirs, info, hit):
    """Construct complementary edits. All writes go to disposable overlay paths."""
    old, new = dirs["previous"], dirs["installed"]
    if not hit or not info["changed"].get(hit["path"], {}).get("both"):
        return None
    name = hit["path"]
    parts = {}
    if hit["compatible"]:
        left = se.propose(old, new, se.Candidate(**hit))
        defs, _ = se.definitions((old / name).read_bytes())
        right = se.propose(
            new,
            old,
            se.Candidate(
                name,
                hit["symbol"],
                defs[hit["symbol"]].start,
                hit["current_seconds"],
                hit["previous_seconds"],
                True,
            ),
        )
        if left and right and left.scope == right.scope == "function":
            parts = {"focus": left, "rest": right}
    for what, base, donor in [("focus", new, old), ("rest", old, new)]:
        dest = dirs[what]
        shutil.copytree(base, dest, copy_function=os.link)
        if parts:
            se.stage(parts[what], dest)
        else:
            path = dest / name
            tmp = path.with_name(path.name + ".replacement")
            with tmp.open("xb") as t:
                t.write((donor / name).read_bytes())
            tmp.replace(path)
    variants = {k: changes(new, dirs[k]) for k in ("focus", "rest")}
    for name_, variant in variants.items():
        if not any(v["syntax"] for v in variant.values()) or not any(
            v["syntax"] for v in changes(old, dirs[name_]).values()
        ):
            return None
    return {"edits": variants, "unit": "function" if parts else "module"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("data/reports"))
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--envs", type=Path)
    p.add_argument("--review", action="store_true", help="Print selected upstream tests for review")
    a = p.parse_args()
    files(a.data, a.fetch)
    if a.envs:
        check_env(a.envs)
    for c, _ in schedule():
        with trees(a.data, c) as dirs:
            record = inventory(dirs, c)
            print(
                "case",
                c["name"],
                len(record["changed"]),
                len(record["definitions"]),
                len(record["panel"]["used"]),
                len(record["panel"]["excluded"]),
                flush=True,
            )
            if a.review:
                for case in record["panel"]["used"]:
                    if "::" not in case:
                        print(case)
                        continue
                    path, fn = case.split("::")
                    print(case)
                    for node in ast.parse((dirs["installed"] / path).read_bytes()).body:
                        if isinstance(node, ast.FunctionDef) and node.name == fn:
                            print(ast.unparse(node))


if __name__ == "__main__":
    main()
