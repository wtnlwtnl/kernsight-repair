"""Pin CPython change sites and prepare bounded streams without running package code."""

from __future__ import annotations

import argparse
import ast
import gzip
import hashlib
import io
import json
import tarfile
from collections import Counter
from pathlib import Path, PurePosixPath

from package_data import obtain

HERE = Path(__file__).resolve().parent
MANIFEST = HERE.parent / "manifests/language.json"
UNPACK = 300 << 20
MAX_MEMBER = 16 << 20
TAR = "Lib/tarfile.py"
CTR = "Modules/_ctypes/cfield.c"
STREAM = ("read", "_read", "__read")
TAG = "        initialized = 1;\n"
START = "    if (!initialized) {\n"
UNTIL = "        _ctypes_init_fielddesc();\n"
CTYPES = ("before", "intro", "repair", "later", "restored")
BUILDS = (*CTYPES, "tarnew")
COHORTS = ("2018", "2026")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, record):
    raw = json.dumps(record, sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2) + "\n"
    if path.exists():
        if path.read_text() != raw:
            raise ValueError("Refusing to overwrite different data in " + path.name)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as f:
        f.write(raw)


def manifest():
    records = json.loads(MANIFEST.read_text())
    projects = [r for r in records.values() if r["category"] == "project"]
    if Counter(r["category"] for r in records.values()) != {
        "project": 14,
        "cpython": 6,
        "headers": 3,
    }:
        raise ValueError("Incomplete pinned data")
    names = {r["name"] for r in projects}
    if len(names) != 7 or Counter((r["name"], r["cohort"]) for r in projects) != Counter(
        (n, year) for n in names for year in COHORTS
    ):
        raise ValueError("Incomplete project pairing")
    return records


def acquire(folder, fetch=False):
    for file, r in manifest().items():
        source = obtain(folder / file, r["url"], r["sha256"], fetch)
        if source.stat().st_size != r["bytes"]:
            raise ValueError("Truncated input")


def cpython(folder, role, dest=None):
    """Extract only a pinned interpreter source tree. Optional hash inventory for patch checks."""
    filename = role + ".tar.gz"
    row = manifest()[filename]
    path = obtain(folder / filename, row["url"], row["sha256"], False)
    selected, hashes = {}, {}
    with tarfile.open(path, "r|gz") as tf:
        for item in tf:
            if item.isdir():
                continue
            p = PurePosixPath(item.name)
            if (
                not item.isfile()
                or p.parts[0] != "cpython-" + row["rev"]
                or len(p.parts) < 2
                or ".." in p.parts
                or item.size > MAX_MEMBER
            ):
                raise ValueError("Unexpected source entry")
            name = "/".join(p.parts[1:])
            if name in hashes:
                raise ValueError("Repeated path")
            raw = tf.extractfile(item).read()
            hashes[name] = sha(raw)
            if name in (TAR, CTR):
                selected[name] = raw
            if dest is not None:
                out = dest / name
                out.parent.mkdir(exist_ok=True, parents=True)
                with out.open("xb") as f:
                    f.write(raw)
                if item.mode & 0o111:
                    out.chmod(0o700)
    return selected, hashes


def repair(raw):
    pattern = (START + UNTIL).encode()
    if raw.count(pattern) != 1:
        raise ValueError("Unexpected initialization site")
    return raw.replace(pattern, (START + TAG + UNTIL).encode(), 1)


def methods(raw):
    (cls,) = (
        node
        for node in ast.parse(raw).body
        if isinstance(node, ast.ClassDef) and node.name == "_Stream"
    )
    sections = {
        m.name: [m.lineno - 1, m.end_lineno]
        for m in cls.body
        if isinstance(m, ast.FunctionDef) and m.name in STREAM
    }
    if list(sections) != list(STREAM) or any(
        x[1] > y[0]
        for x, y in zip(list(sections.values())[:-1], list(sections.values())[1:], strict=True)
    ):
        raise ValueError("Wrong method order")
    return sections


def variants(old, fixed):
    before, after = methods(old), methods(fixed)
    initial, new = old.splitlines(keepends=True), fixed.splitlines(keepends=True)
    sources = {}
    for mask in range(8):
        doc = initial.copy()
        for j in range(2, -1, -1):
            if mask & (1 << j):
                doc[slice(*before[STREAM[j]])] = new[slice(*after[STREAM[j]])]
        chosen = b"".join(doc)
        ast.parse(chosen)
        sources[mask] = chosen
    if sources[7] != fixed or len(set(sources.values())) != 8:
        raise ValueError("Last mask does not reconstruct the patch or sites are redundant")
    return sources


def runtime_changes(a, b):
    return sorted(
        k for k in set(a) | set(b) if a.get(k) != b.get(k) and not k.startswith("Misc/NEWS.d/")
    )


def patches(folder, cache=None):
    modules, trees = {}, {}
    for k in ("before", "intro", "later", "restored", "tarold", "tarnew"):
        modules[k], trees[k] = cpython(folder, k)
    if runtime_changes(trees["tarold"], trees["tarnew"]) != [TAR] or runtime_changes(
        trees["later"], trees["restored"]
    ) != [CTR]:
        raise ValueError("Scope of upstream fix changed")
    if repair(modules["later"][CTR]) != modules["restored"][CTR]:
        raise ValueError("Incorrect one-line backport")
    parts = variants(modules["tarold"][TAR], modules["tarnew"][TAR])
    if cache is not None:
        for mask, raw in parts.items():
            path = cache / "tar" / str(mask) / "tarfile.py"
            path.parent.mkdir(exist_ok=True, parents=True)
            if path.exists():
                if path.read_bytes() != raw:
                    raise ValueError("Cached module differs")
            else:
                path.write_bytes(raw)
    ctr = {k: trees[k][CTR] for k in CTYPES if k != "repair"}
    ctr["repair"] = sha(repair(modules["intro"][CTR]))
    return {
        "ctypes": ctr,
        "introducing": runtime_changes(trees["before"], trees["intro"]),
        "tar": {str(k): sha(v) for k, v in parts.items()},
        "coordinates": {k: methods(modules[k][TAR]) for k in ("tarold", "tarnew")},
    }


def inspect(raw):
    """Independent current-runtime check in seekable mode. Never extract to disk."""
    if len(raw) > UNPACK:
        raise ValueError("large-stream")
    sizes, rows, total = [], [], 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as source:
        for member in source:
            if not member.isfile():
                continue
            if not 0 <= member.size <= MAX_MEMBER or total + member.size > UNPACK:
                raise ValueError("large-entry")
            with source.extractfile(member) as f:
                payload = f.read(MAX_MEMBER + 1)
            if len(payload) != member.size:
                raise ValueError("truncated-entry")
            rows.append([member.name, len(payload), sha(payload)])
            sizes.append(len(payload))
            total += member.size
    if not rows:
        raise ValueError("empty-stream")
    return {
        "members": len(rows),
        "total": sum(sizes),
        "maximum": max(sizes),
        "digest": sha(json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode()),
    }


def transfer(filename, original):
    if len(original) > MAX_MEMBER:
        raise ValueError("large-artifact")
    f = io.BytesIO()
    with tarfile.open(fileobj=f, mode="w", format=tarfile.USTAR_FORMAT) as tf:
        header = tarfile.TarInfo(filename)
        header.size = len(original)
        tf.addfile(header, io.BytesIO(original))
    stream = f.getvalue()
    return stream, gzip.compress(stream, compresslevel=6, mtime=0)


def pair(folder, project, mode):
    data = (folder / project).read_bytes()
    if mode == "package":
        with gzip.GzipFile(fileobj=io.BytesIO(data), mode="rb") as gz:
            raw = gz.read(UNPACK + 1)
        if len(raw) > UNPACK:
            raise ValueError("large-stream")
        return raw, data
    if mode in ("whole", "chunks"):
        return transfer(project, data)
    raise ValueError("Unknown operation")


def panel(folder, cache=None):
    archive = {}
    for project, meta in manifest().items():
        if meta["category"] != "project":
            continue
        sample = {
            "package": project,
            "project": meta["name"],
            "year": meta["cohort"],
            "size": meta["bytes"],
        }
        for mode in ("package", "whole"):
            if mode == "whole" and meta["bytes"] > MAX_MEMBER:
                continue
            key = meta["name"] + "-" + meta["cohort"] + "-" + mode
            try:
                raw, compressed = pair(folder, project, mode)
                info = inspect(raw)
                row = {
                    **sample,
                    **info,
                    "mode": mode,
                    "valid": True,
                    "stream": key,
                    "raw": sha(raw),
                    "gzip": sha(compressed),
                    "bytes": len(raw),
                    "compressed": len(compressed),
                }
            except (tarfile.ReadError, EOFError, gzip.BadGzipFile, ValueError) as e:
                row = {**sample, "mode": mode, "valid": False, "reason": str(e)[:120]}
            else:
                if cache is not None:
                    dest = cache / "streams" / key
                    dest.mkdir(exist_ok=True, parents=True)
                    for kind, data in (("raw", raw), ("gzip", compressed)):
                        path = dest / kind
                        if path.exists():
                            if sha(path.read_bytes()) != row[kind]:
                                raise ValueError("Stream changed")
                        else:
                            with path.open("xb") as f:
                                f.write(data)
                del raw, compressed
            archive[key] = row
            if mode == "whole":
                archive[key[:-5] + "chunks"] = {**row, "mode": "chunks"}
            print(key, row.get("members"), row.get("maximum"), row.get("reason", ""), flush=True)
    return archive


def validate(specs):
    if specs["manifest"] != sha(MANIFEST.read_bytes()):
        raise ValueError("Changed manifest")
    items = specs["inputs"]
    if Counter(r["mode"] for r in items.values()) != {"package": 14, "whole": 10, "chunks": 10}:
        raise ValueError("Incomplete workload roster")
    seen = set()
    for name, r in items.items():
        meta = manifest()[r["package"]]
        if meta["category"] != "project" or name != "-".join(
            [meta["name"], meta["cohort"], r["mode"]]
        ):
            raise ValueError("Incorrect package")
        if r["mode"] != "package" and meta["bytes"] > MAX_MEMBER:
            raise ValueError("Transport selection changed")
        if r["mode"] == "chunks" and r != {**items[name[:-6] + "whole"], "mode": "chunks"}:
            raise ValueError("Changed chunks input")
        seen.add((r["package"], r["mode"]))
    if len(seen) != len(items):
        raise ValueError("Repeated workload")
    if set(specs["patches"]["ctypes"]) != set(CTYPES) or set(specs["patches"]["tar"]) != {
        str(i) for i in range(8)
    }:
        raise ValueError("Incomplete patch roster")


def options(cli):
    cli.add_argument("--data", type=Path, default=Path("data/language"))
    cli.add_argument("--cache", type=Path, default=Path("runs/language-bin"))
    cli.add_argument("--out", type=Path, default=Path("runs/language"))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    options(cli)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    acquire(args.data, args.fetch)
    dest = None if args.verify else args.cache
    doc = {
        "manifest": sha(MANIFEST.read_bytes()),
        "patches": patches(args.data, dest),
        "inputs": panel(args.data, dest),
    }
    validate(doc)
    account = args.out / "inputs.json"
    if args.verify:
        if json.loads(account.read_text()) != doc:
            raise ValueError("Changed source or inputs")
    else:
        save(account, doc)


if __name__ == "__main__":
    main()
