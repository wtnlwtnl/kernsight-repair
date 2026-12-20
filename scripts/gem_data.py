"""Fetch size-bounded gem files and compute a seekable oracle without installing them."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import tarfile
from collections import Counter
from pathlib import Path

import requests

if __package__:
    from . import gem_registry as registry
else:
    import gem_registry as registry

MAXIMUM = 16 << 20
INFLATED = 128 << 20
FILE = 32 << 20
COUNT = 50000
OUT = Path("runs/gems")
GEMS = Path("data/gems")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def fingerprint(rows):
    return sha(json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode())


def manifest():
    doc = json.loads(registry.MANIFEST.read_text())
    entries = doc["entries"]
    if (
        doc["sha256"] != registry.DIGEST
        or Counter(row["group"] for row in entries)
        != {"popular": 100, **{f"size-{n >> 10}": 10 for n in registry.SIZES}}
        or len({row["name"] for row in entries}) != 160
        or len({row["rank"] for row in entries}) != 160
        or not all(r["rank"] == i for i, r in enumerate(entries[:100], 1))
    ):
        raise ValueError("Different input population")
    return entries


def eligible(record):
    if not record.get("file") or not record.get("sha256"):
        return "unavailable"
    if not 0 < record["bytes"] <= MAXIMUM:
        return "size"
    if (
        re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.gem", record["file"]) is None
        or not record["file"].startswith(record["name"] + "-")
        or re.fullmatch(r"[0-9a-f]{64}", record["sha256"]) is None
    ):
        raise ValueError("Unexpected file name or fingerprint")
    return None


def obtain(folder, record, fetch):
    if eligible(record):
        raise ValueError("Excluded input")
    name = record["file"]
    path = folder / name
    if not path.is_file():
        if not fetch:
            raise FileNotFoundError(f"Use --fetch to obtain {name}")
        url = "https://rubygems.org/gems/" + name
        with requests.get(url, timeout=120, stream=True) as reply:
            reply.raise_for_status()
            data = bytearray()
            for part in reply.iter_content(64 << 10):
                data.extend(part)
                if len(data) > record["bytes"]:
                    raise ValueError("Unexpected archive size")
        if len(data) != record["bytes"] or sha(data) != record["sha256"]:
            raise ValueError(f"Download differs for {name}")
        folder.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as f:
            f.write(data)
    if path.stat().st_size != record["bytes"] or sha(path.read_bytes()) != record["sha256"]:
        raise ValueError(f"Source changed for {name}")
    return path


def reader(payload, outer=False):
    """Independent raw tar parser in a different version and seekable mode."""
    files = []
    bodies = []
    total = 0
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as stream:
        for i, member in enumerate(stream):
            if i >= COUNT:
                raise ValueError("member count")
            if not member.isfile():
                continue
            total += member.size
            if member.sparse or not 0 <= member.size <= FILE or total > INFLATED:
                raise ValueError("member shape or size")
            with stream.extractfile(member) as f:
                contents = f.read(FILE + 1)
            if len(contents) != member.size:
                raise ValueError("truncated member")
            files.append([member.name, member.size, sha(contents)])
            if outer and member.name == "data.tar.gz":
                bodies.append(contents)
    if not files:
        raise ValueError("no regular entries")
    if outer and len(bodies) != 1:
        raise ValueError("data member count")
    return {
        "files": len(files),
        "bytes": total,
        "max": max(n for _, n, _ in files),
        "squared": sum(n * n for _, n, _ in files),
        "digest": fingerprint(files),
    }, bodies[0] if outer else None


def oracle(raw):
    if len(raw) > MAXIMUM:
        raise ValueError("oversize archive")
    shell, payload = reader(raw, True)
    with gzip.GzipFile(fileobj=io.BytesIO(payload)) as f:
        unzipped = f.read(INFLATED + 1)
    if len(unzipped) > INFLATED:
        raise ValueError("inner tar too large")
    core, _ = reader(unzipped)
    return {"inflated": len(unzipped), "stages": [shell, core]}


def preflight(folder, fetch):
    out = {}
    for i, record in enumerate(manifest(), 1):
        name = record["name"]
        reason = eligible(record)
        if reason:
            out[name] = {"excluded": reason}
            continue
        path = obtain(folder, record, fetch)
        try:
            out[name] = oracle(path.read_bytes())
        except (ValueError, tarfile.TarError, gzip.BadGzipFile, EOFError):
            out[name] = {"excluded": "member, format or expansion bound"}
        if i % 10 == 0 or "excluded" in out[name]:
            print(i, name, record["bytes"], out[name].get("excluded", "checked"), flush=True)
    return out


def save(dest, doc):
    with dest.open("x") as f:
        json.dump(doc, f, sort_keys=True, indent=2)
        f.write("\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=OUT)
    cli.add_argument("--data", type=Path, default=GEMS)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    dest = args.out / "inputs.json"
    doc = preflight(args.data, args.fetch)
    if args.verify:
        if json.loads(dest.read_text()) != doc:
            raise ValueError("Different archive contents")
    else:
        save(dest, doc)
    print(Counter(r.get("excluded", "valid") for r in doc.values()))
