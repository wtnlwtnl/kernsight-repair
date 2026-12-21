"""Small reader for the query-provider-only subset of measureme format v9.

Layout references (12.0.3 tag in rust-lang/measureme) are measureme/src/
{file_header,raw_event,stringtable}.rs and decodeme/src/stringtable.rs.
Reject other event classes and string encodings instead of counting by
substrings. No metadata strings or CPU times are exported.
"""

from __future__ import annotations

import struct
from collections import Counter

FIRST = 100000003


def queries(data):
    version = bytes([9, 0, 0, 0])
    if data[:8] != b"MMPD" + version:
        raise ValueError("measureme format 9 required")
    events, text, idx = (bytearray() for _ in range(3))
    p = 8
    while p < len(data):
        if len(data) - p < 5:
            raise ValueError("short frame")
        kind, size = struct.unpack_from("<BI", data, p)
        p += 5
        if kind > 2 or p + size > len(data):
            raise ValueError("bad frame")
        (events, text, idx)[kind].extend(data[p : p + size])
        p += size
    if (
        events[:8] != b"MMES" + version
        or text[:8] != b"MMSD" + version
        or idx[:8] != b"MMSI" + version
    ):
        raise ValueError("missing stream")
    locations = dict(struct.iter_unpack("<QQ", idx[8:]))

    def label(i):
        address = i - FIRST if i >= FIRST else locations[i]
        if not 8 <= address < len(text):
            raise ValueError("bad string pointer")
        end = text.index(0xFF, address)
        return text[address:end].decode()

    out = Counter()
    for kind, idx, _, _, _, _ in struct.iter_unpack("<QQIIII", events[8:]):
        category = label(kind)
        if category != "Query":
            raise ValueError("unexpected activity: " + category)
        out[label(idx)] += 1
    if not out:
        raise ValueError("empty profile")
    return out
