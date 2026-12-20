"""Read selective column chunks from the 2026-10-19 CC BY release of GHARuns.

The source is a public historical Parquet export, not the live Actions or log API.
Each response has an exact byte interval and is hashed before reduction.
"""

from __future__ import annotations

import hashlib
import io
import json
import struct
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import requests

BASE = "https://zenodo.org/api/records/23458821/files/"
SIZES = {"runs": 2589419986, "jobs": 2925842534, "steps": 10214423713}
BEGIN, END = "2026-02-01T00:00:00Z", "2026-03-27T00:00:00Z"


def fetch(label, start, end):
    n = SIZES[label]
    if not 0 <= start < end <= n:
        raise ValueError("Invalid interval")
    for attempt in range(6):
        try:
            url = BASE + label + ".parquet/content"
            with requests.get(
                url,
                headers={"Range": f"bytes={start}-{end - 1}", "Accept-Encoding": "identity"},
                timeout=(25, 120),
                stream=True,
            ) as r:
                if r.status_code == 429:
                    time.sleep(max(30, int(r.headers.get("Retry-After", "60"))))
                    continue
                r.raise_for_status()
                if (
                    r.status_code != 206
                    or r.headers.get("Content-Range") != f"bytes {start}-{end - 1}/{n}"
                ):
                    raise ValueError("Unexpected interval from source")
                raw = r.content
                if len(raw) != end - start:
                    raise ValueError("Truncated response")
                return raw
        except (OSError, requests.RequestException, ValueError):
            if attempt == 5:
                raise
            time.sleep(min(90, 2**attempt * 3))
    raise RuntimeError("GHARuns source rate limit")


class Span(io.RawIOBase):
    """Seekable view of a single chunk. Refuse all unsupplied bytes, including gaps."""

    def __init__(self, size, offset, data):
        self.size = size
        self.offset = offset
        self.data = data
        self.pos = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, n, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + n
        if not 0 <= self.pos <= self.size:
            raise ValueError("Invalid seek")
        return self.pos

    def read(self, n=-1):
        if n < 0:
            n = self.size - self.pos
        x = self.pos - self.offset
        if not 0 <= x <= x + n <= len(self.data):
            raise ValueError("A required column is missing from the interval")
        self.pos += n
        return self.data[x : x + n]


def statistics(group, column):
    c = group.column(column)
    return c.statistics if c.is_stats_set and c.statistics.has_min_max else None


def overlap(meta, j):
    column = meta.schema.names.index("run_started_at")
    stats = statistics(meta.row_group(j), column)
    return not stats or stats.min < END and stats.max >= BEGIN


def hit(meta, j, column, needed):
    stats = statistics(meta.row_group(j), meta.schema.names.index(column))
    return bool(needed) and (not stats or any(stats.min <= n <= stats.max for n in needed))


def proof(start, raw):
    return {"first": start, "end": start + len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def footer(label, cache):
    cache.mkdir(exist_ok=True, parents=True)
    path = cache / (label + ".footer")
    n = SIZES[label]
    if not path.exists():
        size = fetch(label, n - 8, n)
        if size[4:] != b"PAR1":
            raise ValueError("Unexpected Parquet tail")
        k = struct.unpack("<I", size[:4])[0]
        if not 0 < k <= 40_000_000:
            raise ValueError("Unexpected metadata size")
        body = fetch(label, n - k - 8, n)
        if body[-8:] != size:
            raise ValueError("Changed metadata")
        with path.open("xb") as handle:
            handle.write(body)
    body = path.read_bytes()
    meta = pq.read_metadata(pa.BufferReader(b"PAR1" + body))
    return meta, proof(n - len(body), body)


def span(meta, j, cols):
    row = meta.row_group(j)
    starts = []
    ends = []
    for name in cols:
        column = row.column(meta.schema.names.index(name))
        start = (
            column.dictionary_page_offset if column.has_dictionary_page else column.data_page_offset
        )
        starts.append(start)
        ends.append(start + column.total_compressed_size)
    return min(starts), max(ends)


def decode(meta, j, cols, total, start, raw):
    expected = span(meta, j, cols)
    if expected != (start, start + len(raw)):
        raise ValueError("Wrong column chunk range")
    with Span(total, start, raw) as file:
        table = pq.ParquetFile(file, metadata=meta, pre_buffer=False).read_row_group(
            j, columns=cols, use_threads=False
        )
    if table.num_rows != meta.row_group(j).num_rows or set(table.column_names) != set(cols):
        raise ValueError("Wrong filtered table")
    return table


def get(label, meta, j, cols):
    start, end = span(meta, j, cols)
    raw = fetch(label, start, end)
    return decode(meta, j, cols, SIZES[label], start, raw), proof(start, raw)


def save(path: Path, data):
    """Use a fresh side file per row group. No partial chunk is reused."""
    temp = path.with_suffix(".partial")
    temp.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False))
    temp.replace(path)
