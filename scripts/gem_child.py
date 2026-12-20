"""Inventory a gem with the pinned stream reader. Compatible with 3.8.0a0."""

import hashlib
import io
import json
import resource
import sys
import time

LIMIT = 16 << 20
INFLATED = 128 << 20
FILE = 32 << 20
COUNT = 50000


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def consume(tar, source, outer):
    buf = io.BytesIO(source)
    records = []
    total = 0
    mode = "r|" if outer else "r|gz"
    start = time.perf_counter_ns()
    with tar.open(mode=mode, fileobj=buf) as series:
        for i, member in enumerate(series):
            if i >= COUNT:
                raise ValueError("Excessive member count")
            if not member.isfile():
                continue
            total += member.size
            if member.sparse or not 0 <= member.size <= FILE or total > INFLATED:
                raise ValueError("Bad member")
            with series.extractfile(member) as f:
                contents = f.read()
            if len(contents) != member.size:
                raise ValueError("Truncated file")
            records.append((member.name, contents))
    elapsed = time.perf_counter_ns() - start
    return elapsed, records


def receipt(interval, records):
    rows = [[name, len(raw), sha(raw)] for name, raw in records]
    return {
        "ns": interval,
        "files": len(rows),
        "digest": sha(json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode()),
    }


def run(tar, raw):
    if len(raw) > LIMIT:
        raise ValueError("Input limit")
    first, outer = consume(tar, raw, True)
    payload = [entry for name, entry in outer if name == "data.tar.gz"]
    if len(payload) != 1:
        raise ValueError("No unique data member")
    second, inner = consume(tar, payload[0], False)
    return [receipt(first, outer), receipt(second, inner)]


def main():
    import tarfile

    if tarfile.__file__ != "/module/tarfile.py" or sys.version_info[:2] != (3, 8):
        raise ValueError("Different interpreter or module")
    with open(tarfile.__file__, "rb") as f:
        module = sha(f.read())
    with open("/input.gem", "rb") as f:
        raw = f.read(LIMIT + 1)
    info = {
        "module": module,
        "archive": sha(raw),
        "stages": run(tarfile, raw),
        "rss": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    print(json.dumps(info, sort_keys=True))


if __name__ == "__main__":
    main()
