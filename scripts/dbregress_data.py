"""Read the released DBRegress audit and construct source interventions without running SQLite."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import itertools
import json
import tarfile
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

from package_data import obtain

HERE = Path(__file__).resolve().parent
MANIFEST = HERE.parent / "manifests/dbregress.json"
ROOT = "DBRegress-Dataset/"
AUDIT = "benchmark-dynamic/review22/audit.json"
STAGES = ("primary", "control")
BOUNDARY = ("base", "candidate", "fixed")
DRIVERS = {
    "sqlite_compatible_driver.c",
    "sqlite_driver.c",
    "sqlite_size_hint_driver.c",
    "sqlite_insert_driver.c",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def signature(obj):
    return digest(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def save(path, doc):
    data = json.dumps(doc, sort_keys=True, indent=2, allow_nan=False) + "\n"
    if path.exists():
        if data != path.read_text():
            raise ValueError(f"Refusing to change {path.name}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as f:
        f.write(data)


def acquire(folder, fetch=False):
    spec = json.loads(MANIFEST.read_text())
    path = obtain(folder / "DBRegress-Dataset.zip", spec["source"], spec["sha256"], fetch)
    for rev, h in spec["tar_sha256"].items():
        obtain(folder / (rev + ".tar.gz"), spec["engine"] + rev, h, fetch)
    return path


def fixtures(path):
    """Return the 12 historical version triplets, inputs and unmodified native harnesses."""
    with zipfile.ZipFile(path) as z:

        def read(key, expected=None):
            raw = z.read(ROOT + key)
            if expected and digest(raw) != expected:
                raise ValueError(f"Wrong fixture {key}")
            return raw

        members = json.loads(read(AUDIT))["members"]
        group = [r for r in members if r["database"] == "sqlite"]
        known = json.loads(MANIFEST.read_text())["tar_sha256"]
        if len(members) != 22 or len(group) != 12 or len({r["record_id"] for r in group}) != 12:
            raise ValueError("Incomplete audit")
        if Counter(rev for r in group for rev in r["versions"].values()) != Counter(known.keys()):
            raise ValueError("Unexpected version roster")
        for row in group:
            revs = row["versions"]
            if row["audit_errors"] or set(revs) != set(BOUNDARY):
                raise ValueError("Invalid membership")
            key = row["reference_manifest"]
            cfg = json.loads(read(key, row["reference_manifest_sha256"]))
            d = cfg.get("driver", "references/sqlite_driver.c")
            if d.removeprefix("references/") not in DRIVERS:
                raise ValueError("Unexpected driver")
            files = {"driver.c": read("benchmark-dynamic/" + d)}
            for field in ("setup", *STAGES):
                pin = str(PurePosixPath(key).parent / cfg[field])
                files[field] = read(pin, row["fixture_sha256"][pin])
            flags = cfg.get("extra_cflags", [])
            if flags not in ([], ["-DSQLITE_ENABLE_FTS3"]):
                raise ValueError("Unexpected C flags")
            name = row["record_id"].split(":")[1]
            if not name or name in (".", "..") or "/" in name:
                raise ValueError("Invalid case")
            yield (
                {
                    "name": name,
                    "versions": revs,
                    "type": row["task_track"],
                    "fixtures": {k: digest(v) for k, v in files.items()},
                    "driver": d,
                    "flags": flags,
                    "manifest": key,
                    "timeout": cfg.get("timeout_seconds", 120),
                    "repeats": cfg["repeats"],
                    "expected": row["expected_results"],
                },
                files,
            )


def unpack(path, rev, dest=None):
    index = {}
    selected = {}
    with tarfile.open(path, "r|gz", bufsize=1 << 18) as z:
        for item in z:
            z.members.clear()
            if item.isdir():
                continue
            parts = PurePosixPath(item.name).parts
            if (
                not item.isfile()
                or len(parts) < 2
                or parts[0] != "sqlite-" + rev
                or ".." in parts
                or "\\" in item.name
                or item.size > 32 << 20
            ):
                raise ValueError("Unexpected SQLite source member")
            name = "/".join(parts[1:])
            raw = z.extractfile(item).read()
            if name in index:
                raise ValueError("Repeated entry")
            index[name] = digest(raw)
            if relevant(name) or name in ("manifest", "manifest.uuid", "VERSION"):
                selected[name] = raw
            if dest is not None:
                output = dest.joinpath(*parts[1:])
                output.parent.mkdir(exist_ok=True, parents=True)
                with output.open("xb") as f:
                    f.write(raw)
                if item.mode & 0o111:
                    output.chmod(0o700)
    return index, selected


def relevant(name):
    p = PurePosixPath(name)
    return (
        name.startswith(("src/", "ext/fts3/"))
        and p.suffix in {".c", ".h", ".y"}
        and not (p.name.startswith("test") and p.suffix == ".c")
    )


def operations(before, after):
    """Group adjacent diff runs just as unified diff does. Intervals are zero-based, half-open."""
    old = before.splitlines(keepends=True)
    new = after.splitlines(keepends=True)
    op = difflib.SequenceMatcher(None, old, new, autojunk=False)
    return [
        [[a, b, c, d] for tag, a, b, c, d in g if tag != "equal"] for g in op.get_grouped_opcodes(3)
    ]


def units(base, installed):
    changes = sorted(
        x for x in base.keys() | installed.keys() if relevant(x) and base.get(x) != installed.get(x)
    )
    if len(changes) == 1 and changes[0] in base and changes[0] in installed:
        (name,) = changes
        return [{"file": name, "parts": g} for g in operations(base[name], installed[name])]
    return [{"file": name, "parts": None} for name in changes]


def partitions(n, k):
    if not 1 <= k <= n:
        raise ValueError("Impossible partition")
    q, r = divmod(n, k)
    cuts = [q * i + min(r, i) for i in range(k + 1)]
    return [list(range(a, b)) for a, b in itertools.pairwise(cuts)]


def replace(base, installed, split, selection):
    """Construct file replacements. A missing Base file is a deletion."""
    result = {}
    edits = {}
    if len(set(selection)) != len(selection) or not set(selection) <= set(range(len(split))):
        raise ValueError("Invalid selection")
    for j in sorted(selection):
        u = split[j]
        name = u["file"]
        if not relevant(name) or ".." in PurePosixPath(name).parts:
            raise ValueError("Unexpected edit target")
        if u["parts"] is None:
            result[name] = base.get(name)
        else:
            edits.setdefault(name, []).extend(u["parts"])
    for name, op in edits.items():
        old = base[name].splitlines(keepends=True)
        data = installed[name].splitlines(keepends=True)
        for a, b, c, d in reversed(op):
            data[c:d] = old[a:b]
        result[name] = b"".join(data)
    return result


def describe(folder, spec):
    archives = {}
    snapshots = {}
    info = {}
    for k in BOUNDARY:
        sha = spec["versions"][k]
        index, files = unpack(folder / (sha + ".tar.gz"), sha)
        info[k] = {
            "fossil": files["manifest.uuid"].decode().strip(),
            "version": files["VERSION"].decode().strip(),
            "day": next(
                row[2:12].decode()
                for row in files["manifest"].splitlines()
                if row.startswith(b"D ")
            ),
        }
        snapshots[k] = files
        archives[k] = index
    base = snapshots["base"]
    after = snapshots["candidate"]
    parents = next(
        line.split()[1:] for line in after["manifest"].splitlines() if line.startswith(b"P ")
    )
    if info["base"]["fossil"].encode() != parents[0]:
        raise ValueError(f"Not a first-parent pair for {spec['name']}")
    u = units(base, after)
    all_files = replace(base, after, u, range(len(u)))
    if not all(v == base.get(k) for k, v in all_files.items()):
        raise ValueError("Full reversal missed a change")
    paths = sorted(
        n
        for n in archives["base"].keys() | archives["candidate"].keys()
        if archives["base"].get(n) != archives["candidate"].get(n)
    )
    if {x for x in paths if relevant(x)} != set(all_files):
        raise ValueError("Incomplete reversal")
    changes = {n: {"old": len(base.get(n, b"")), "new": len(after.get(n, b""))} for n in all_files}
    return {
        **spec,
        "history": info,
        "parents": len(parents),
        "paths": paths,
        "tests": [n for n in paths if n.endswith(".test") and n in archives["candidate"]],
        "size": changes,
        "units": u,
    }


def validate(roster):
    spec = json.loads(MANIFEST.read_text())
    if len(roster) != 12 or Counter(
        rev for r in roster for rev in r["versions"].values()
    ) != Counter(spec["tar_sha256"].keys()):
        raise ValueError("Source inventory mismatch")
    for item in roster:
        if set(item["size"]) != {u["file"] for u in item["units"]}:
            raise ValueError("Inconsistent edit sites")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data/dbregress"))
    cli.add_argument("--out", type=Path, default=Path("runs/dbregress"))
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    path = acquire(args.data, args.fetch)
    rows = []
    for spec, _ in fixtures(path):
        item = describe(args.data, spec)
        print(
            spec["name"],
            item["history"]["candidate"]["day"],
            len(item["size"]),
            len(item["units"]),
            len(item["tests"]),
            flush=True,
        )
        rows.append(item)
    validate(rows)
    dest = args.out / "sources.json"
    if args.verify:
        if json.loads(dest.read_text()) != rows:
            raise ValueError("Changed source data")
    else:
        save(dest, rows)


if __name__ == "__main__":
    main()
