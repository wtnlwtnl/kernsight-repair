"""Export the unrounded data behind the printed marks, inside an optional context."""

from __future__ import annotations

import csv
import io
import math
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

_export = ContextVar("source_export", default=None)


class Sheets:
    def __init__(self, out: Path):
        self.out = out
        self.rows = defaultdict(list)
        self.plots = []

    def export(self):
        for name, rows in self.rows.items():
            if any(tuple(r) != tuple(rows[0]) for r in rows):
                raise ValueError(f"Inconsistent columns in {name}")
            with (self.out / f"{name}.csv").open("x", encoding="utf8", newline="") as stream:
                table = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
                table.writeheader()
                table.writerows(rows)


@contextmanager
def capture(out: Path):
    sheets = Sheets(out)
    token = _export.set(sheets)
    try:
        yield sheets
        sheets.export()
    finally:
        _export.reset(token)


def record(sheet: str, **fields):
    book = _export.get()
    if book is not None:
        if not sheet.replace("_", "").isalnum() or not fields:
            raise ValueError("Use a local sheet name and at least one column")
        for cell in fields.values():
            if cell is not None and not isinstance(cell, str) and not math.isfinite(cell):
                raise ValueError(f"Nonfinite observation on {sheet}")
        book.rows[sheet].append(fields)


def vector_copy(fig, name: str):
    book = _export.get()
    if book is not None:
        if name in book.plots:
            raise ValueError(f"Duplicate figure {name}")
        buffer = io.BytesIO()
        fig.savefig(buffer, format="svg", metadata={"Creator": "Matplotlib", "Date": None})
        with (book.out / f"{name}.svg").open("xb") as target:
            target.write(buffer.getvalue())
        book.plots.append(name)
