"""Select immutable RubyGems archives from the public weekly counts. Never execute SQL."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import tarfile
from collections import Counter
from pathlib import Path

URL = (
    "https://s3-us-west-2.amazonaws.com/rubygems-dumps/"
    "production/public_postgresql/2026.12.14.21.21.01/public_postgresql.tar"
)
DIGEST = "aa35831f1317ee1a4defb5fc7969f333283077daeeeb29ea69e5dce3953e7fb9"
MANIFEST = Path(__file__).resolve().parents[1] / "manifests/gems.json"
SIZES = tuple(1 << n for n in range(18, 24))
PREFERENCE = (b"x86_64-linux-gnu", b"x86_64-linux", b"ruby")
COLUMNS = {
    "gem_downloads": "rubygem_id version_id count",
    "rubygems": "id name indexed",
    "versions": "id rubygem_id number indexed prerelease platform position full_name size sha256",
}


def selected(text):
    """Read only the specified COPY blocks of a known public plain-text snapshot."""
    current = None
    seen = set()
    for line in text:
        if current is None:
            if line.startswith(b"COPY public."):
                head, tail = line.split(b" (", 1)
                key = head.split(b".")[-1].decode("ascii")
                if key in COLUMNS:
                    if key in seen:
                        raise ValueError("Repeated registry section")
                    current = key
                    seen.add(key)
                    fields = tail.split(b")")[0].decode("ascii").replace('"', "").split(", ")
                    indices = tuple(fields.index(k) for k in COLUMNS[key].split())
            continue
        if line == b"\\.\n":
            current = None
            continue
        raw = line.rstrip(b"\n").split(b"\t")
        if len(raw) != len(fields):
            raise ValueError("Malformed COPY row")
        yield current, tuple(raw[j] for j in indices)
    if current or seen != COLUMNS.keys():
        raise ValueError("Missing registry data")


def registry(rows):
    counts = {}
    names = {}
    latest = {}
    total = Counter()
    for kind, record in rows:
        total[kind] += 1
        if kind == "gem_downloads":
            package, version, count = record
            if version == b"0":
                if package in counts:
                    raise ValueError("Duplicate download aggregate")
                counts[package] = int(count)
        elif kind == "rubygems":
            package, name, active = record
            if active == b"t":
                names[package] = name
        else:
            ident, package, _, active, pre, platform, pos, *_ = record
            if active != b"t" or pre != b"f" or platform not in PREFERENCE:
                continue
            key = (int(pos), PREFERENCE.index(platform), -int(ident))
            if package not in latest or latest[package][0] > key:
                latest[package] = (key, record)
    ranks = sorted(names, key=lambda x: (-counts.get(x, 0), names[x]))
    used = Counter()
    entries = []
    for rank, package in enumerate(ranks, 1):
        choice = latest.get(package)
        size = 0
        if choice and choice[1][-2] != b"\\N":
            size = int(choice[1][-2])
        group = (
            "popular"
            if rank <= 100
            else next((f"size-{n >> 10}" for n in SIZES if n <= size < 2 * n), "")
        )
        if not group or (rank > 100 and used[group] >= 10):
            continue
        entry = {
            "group": group,
            "rank": rank,
            "name": names[package].decode(),
            "downloads": counts[package],
        }
        if choice:
            ident, _, version, _, _, platform, pos, filename, _, sha = choice[1]
            entry.update(
                version_id=int(ident),
                version=version.decode(),
                position=int(pos),
                platform=platform.decode(),
                file=filename.decode() + ".gem",
                bytes=size,
                sha256=None if sha == b"\\N" else base64.b64decode(sha, validate=True).hex(),
            )
        used[group] += 1
        entries.append(entry)
    if len(entries) != 160:
        raise ValueError(f"Incomplete cohorts: {used}")
    return {
        "registry": URL,
        "sha256": DIGEST,
        "source_counts": dict(total),
        "indexed_names": len(names),
        "groups": dict(used),
        "entries": entries,
    }


def extract(dump):
    digest = hashlib.sha256()
    with dump.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    if digest.hexdigest() != DIGEST:
        raise ValueError("Different registry snapshot")
    with tarfile.open(dump, "r:") as archive:
        table = archive.getmember("public_postgresql/databases/PostgreSQL.sql.gz")
        with archive.extractfile(table) as src, gzip.GzipFile(fileobj=src) as f:
            return registry(selected(f))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    doc = extract(args.dump)
    if args.verify:
        if json.loads(args.manifest.read_text()) != doc:
            raise ValueError("Different selection")
    else:
        with args.manifest.open("x") as out:
            json.dump(doc, out, indent=2)
            out.write("\n")
    print({k: v for k, v in doc.items() if k != "entries"})
