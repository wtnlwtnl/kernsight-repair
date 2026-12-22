"""Read per-symbol instruction counts from a Cachegrind Ir profile."""

import re
from collections import Counter

from blob_inputs import digest
from records import check


def label(value):
    # Keep symbols for diagnosis. Remove paths from unresolved labels. Do
    # not silently unite long function names that start with the same text.
    if value.startswith("0x") and re.match(r"^0x[0-9a-fA-F]+(:|$)", value):
        return "???:address"
    if "/" in value and (" /" in value or value.startswith("/") or "/dev/shm/" in value):
        return "???:path"
    check(value and "\n" not in value and "\r" not in value, "cachegrind name")
    if len(value) > 400:
        return value[:240] + "...#" + digest(value.encode())
    return value


def parse(lines):
    counts = Counter()
    summaries = []
    symbols = {}
    current = None
    events = []
    for line in lines:
        line = line.rstrip()
        if line.startswith("events:"):
            events.append(line.split()[1:])
        elif line.startswith("fn="):
            raw = line[3:]
            m = re.match(r"^\((\d+)\)(?: (.*))?$", raw)
            if m:
                key, value = m.groups()
                if value is not None:
                    check(symbols.setdefault(key, value) == value, "redefined symbol")
                raw = symbols[key]
            current = label(raw)
        elif line.startswith("summary:"):
            summaries.append(int(line.split()[1]))
        elif line and line[0] in "0123456789*+-":
            fields = line.split()
            check(len(fields) == 2 and current is not None, "unexpected profile line")
            counts[current] += int(fields[-1])
        elif line and not line.startswith(("desc:", "cmd:", "fl=", "ob=", "positions:", "#")):
            raise ValueError(f"unexpected cachegrind record {line[:12]!r}")
    check(
        events == [["Ir"]] and summaries == [sum(counts.values())] and summaries[0] > 0,
        "profile total",
    )
    return counts
