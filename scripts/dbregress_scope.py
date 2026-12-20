"""Audit source scope after timing. Do any non-comment changes remain?"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

import dbregress_data as data

FLAGS = ["-P", "-dD", "-fpreprocessed", "-"]


def normalized(raw):
    """Remove comments with GNU cpp. Keep directives without including external files."""
    # -fpreprocessed omits phase-two splicing. Do it explicitly before
    # stripping comments so that continued literals remain intact.
    text = raw.replace(b"\\\r\n", b"").replace(b"\\\n", b"")
    result = subprocess.run(
        ["cpp", *FLAGS],
        input=text,
        capture_output=True,
        env={**os.environ, "LC_ALL": "C"},
        check=True,
        timeout=30,
    )
    # This mode intentionally retains both sides of every #if. Macro
    # definitions for different architectures can have the same name.
    for row in result.stderr.splitlines():
        if not (
            row.endswith((b'" redefined', b"note: this is the location of the previous definition"))
        ):
            raise ValueError(f"Unexpected diagnostic {row[:160]!r}")
    return result.stdout


def fingerprint(raw):
    if raw is None:
        return None
    return [data.digest(raw), data.digest(normalized(raw))]


def signature(root):
    return {
        f: data.digest((root / f).read_bytes())
        for f in ("sources.json", "study.json", "build.json")
    }


def audit(root, folder, records, fetch=False):
    data.acquire(folder, fetch)
    inventory = {}
    for spec, study in records:
        name = spec["name"]
        if not study["supported"]:
            continue
        source = []
        for side in ("base", "candidate"):
            rev = spec["versions"][side]
            _, files = data.unpack(folder / (rev + ".tar.gz"), rev)
            source.append(files)
        base, candidate = source
        units = data.units(base, candidate)
        if units != spec["units"]:
            raise ValueError("Unexpected update")
        result = candidate | data.replace(base, candidate, units, study["units"])
        inventory[name] = {
            file: [fingerprint(x.get(file)) for x in (base, candidate, result)]
            for file in sorted({v["file"] for v in units})
        }
        print(name, "compared", len(inventory[name]), "source files", flush=True)
    return {
        "program": data.digest(Path(__file__).read_bytes()),
        "source": signature(root),
        "cpp": subprocess.check_output(["cpp", "-dumpfullversion"], text=True).strip(),
        "flags": FLAGS,
        "settings": inventory,
    }


def equal(left, right, kind):
    if left is None or right is None:
        return left == right
    return left[kind] == right[kind]


def classify(files):
    """Distinguish unchanged material from reversion and the preserved changes."""
    out = {"raw": [], "after_cpp": [], "reverted_cpp": [], "comment_only": []}
    for name, (base, new, post) in files.items():
        if equal(base, new, 0):
            raise ValueError("Expected a changed source file")
        before_changed = not equal(base, new, 1)
        retained = not equal(base, post, 1)
        altered = not equal(new, post, 1)
        if not equal(base, post, 0):
            out["raw"].append(name)
        if retained:
            out["after_cpp"].append(name)
        if altered:
            out["reverted_cpp"].append(name)
        if not before_changed:
            out["comment_only"].append(name)
    return out


def aliases(build):
    hashes = {s["key"]: s["artifacts"]["runner"] for s in build["builds"] if s["ok"]}
    by_digest = {}
    for arm, key in build["versions"].items():
        by_digest.setdefault(hashes[key], []).append(arm)
    return sorted(sorted(v) for v in by_digest.values() if len(v) > 1)


def study(root, doc, records):
    if (
        doc["source"] != signature(root)
        or doc["flags"] != FLAGS
        or doc["program"] != data.digest(Path(__file__).read_bytes())
    ):
        raise ValueError("Updated source inventory or script")
    builds = {v["name"]: v for v in json.loads((root / "build.json").read_text())["cases"]}
    output = {}
    for spec, summary in records:
        if not summary["supported"]:
            continue
        name = spec["name"]
        files = doc["settings"][name]
        if set(files) != {v["file"] for v in spec["units"]} or summary["name"] != name:
            raise ValueError("Unpaired record")
        row = classify(files)
        if bool(row["raw"]) != summary["partial"] or not row["reverted_cpp"]:
            raise ValueError("Unexpected reversion")
        output[name] = row | {"same_binary": aliases(builds[name])}
    if set(output) != set(doc["settings"]):
        raise ValueError("Additional recorded case")
    return {
        "supported": len(output),
        "partial": sum(bool(x["raw"]) for x in output.values()),
        "retained_after_cpp": sum(bool(x["after_cpp"]) for x in output.values()),
        "cases": output,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/dbregress"))
    cli.add_argument("--data", type=Path, default=Path("data/dbregress"))
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    root = args.out
    cases = json.loads((root / "study.json").read_text())["cases"]
    selected = {v["name"]: v for v in cases}
    records = [
        (spec, selected[spec["name"]]) for spec in json.loads((root / "sources.json").read_text())
    ]
    if len(records) != len(selected) or len(records) != len(cases):
        raise ValueError("Inconsistent census")
    dest = root / "scope-inputs.json"
    if not args.verify:
        data.save(dest, audit(root, args.data, records, args.fetch))
    result = study(root, json.loads(dest.read_text()), records)
    stats = root / "scope.json"
    if args.verify:
        if result != json.loads(stats.read_text()):
            raise ValueError("Scope audit changed")
    else:
        data.save(stats, result)
    print(result)


if __name__ == "__main__":
    main()
