"""Input generator and NumPy oracle for the Polars migration.

Only the questions are adapted from H2O.ai's database benchmark. No Polars
codes, expressions, output values or observed lengths enter this oracle.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

TASKS = tuple(f"G{i}" for i in range(1, 11)) + tuple(f"J{i}" for i in range(1, 6))
BOUNDARY = (-1, -2, -3, -4)
KEYS = (
    ("id1",),
    ("id1", "id2"),
    ("id3",),
    ("id4",),
    ("id6",),
    ("id4", "id5"),
    ("id3",),
    ("id6",),
    ("id2", "id4"),
    tuple(f"id{i}" for i in range(1, 7)),
)
VALUES = (
    ("s",),
    ("s",),
    ("s", "m"),
    ("a", "b", "c"),
    ("a", "b", "c"),
    ("median", "sd"),
    ("gap",),
    ("top",),
    ("r2",),
    ("s", "count"),
)
JOIN_KEYS = ("id1", "id3", "id3", "text", "large")
TOL = 2e-10


@dataclass(frozen=True)
class Data:
    columns: dict[str, np.ndarray]
    dimensions: dict[str, dict[str, np.ndarray]]
    medium_labels: list[str] | None

    def labels(self, values):
        if self.medium_labels is None:
            raise ValueError("Unexpected string join")
        return [self.medium_labels[i] for i in values]


def generate(seed, size, jobs):
    if (
        type(seed) is not int
        or size not in (8192, 65536)
        or not jobs
        or not set(jobs) <= set(TASKS)
    ):
        raise ValueError("Bad ticket or report specification")
    if seed < 0 and seed not in BOUNDARY:
        raise ValueError("Unknown probe")
    n = (1, 7, 33, 65)[-seed - 1] if seed < 0 else size
    medium = max(8, n // 16)
    big = max(n, 8)
    gen = np.random.default_rng(seed if seed >= 0 else 400 - seed)
    lengths = (16, 16, medium, 16, 16, medium)
    # All versions and all choices of engine receive identical arrays.
    cols = {
        f"id{i}": gen.integers(width, size=n, dtype=np.int64) for i, width in enumerate(lengths, 1)
    }
    cols["large"] = gen.integers(big, size=n, dtype=np.int64)
    cols["rid"] = np.arange(n, dtype=np.int64)
    cols["v1"] = gen.integers(1, 11, n, dtype=np.int64)
    cols["v2"] = gen.integers(1, 21, n, dtype=np.int64)
    cols["v3"] = gen.integers(-120, 401, n, dtype=np.int64).astype(np.float64) / 8
    if seed == -2:
        for col, column in cols.items():
            if col != "rid":
                column.fill(2)
    if seed == -3:
        for name in ("id1", "id3", "large"):
            cols[name].fill(0)
        cols["v3"][:] = np.arange(n) % 3
    if seed == -4:
        for col, column in cols.items():
            if col.startswith("id"):
                column %= 2
        cols["v1"][:] = 3
        cols["v3"][:] = np.arange(n) % 2
    dims = {}
    widths = {"id1": 16, "id3": medium, "large": big, "text": medium}
    for key in sorted({JOIN_KEYS[int(q[1:]) - 1] for q in jobs if q.startswith("J")}):
        x = np.arange(widths[key], dtype=np.int64)
        x = x[x % 5 != 0]
        dims[key] = {key: x, "lookup": 7 * x + 5}
    labels = [f"key{i:05}" for i in range(medium)] if "text" in dims else None
    return Data(cols, dims, labels)


@dataclass(frozen=True)
class Expected:
    columns: tuple[str, ...]
    keys: int
    rows: np.ndarray
    exact: bool

    def check(self, names, array):
        """Order is not part of the API. Each row including duplicates must match."""
        if (
            tuple(names) != self.columns
            or array.shape != self.rows.shape
            or array.dtype.kind not in "fiu"
        ):
            return False
        if self.keys == 1:
            order = np.argsort(array[:, 0], kind="stable")
        else:
            order = np.lexsort(tuple(array[:, i] for i in reversed(range(self.keys))))
        observed = array[order]
        if self.exact:
            return bool(np.array_equal(observed, self.rows, equal_nan=True))
        return bool(
            np.array_equal(observed[:, : self.keys], self.rows[:, : self.keys])
            and np.allclose(
                observed[:, self.keys :],
                self.rows[:, self.keys :],
                rtol=TOL,
                atol=TOL,
                equal_nan=True,
            )
        )


def answer(data: Data, task: str):
    """Normalize only result row order. No sampling of outputs or checksum shortcuts."""
    index = TASKS.index(task)
    cols = data.columns
    if index >= 10:
        key = JOIN_KEYS[index - 10]
        values = cols["id3" if key == "text" else key]
        keep = values % 5 != 0
        result = np.where(keep, 7 * values + 5, np.nan)
        if task == "J3":
            keep = np.ones(len(values), dtype=bool)
        matrix = np.column_stack((cols["rid"][keep], cols["v1"][keep], result[keep]))
        return Expected(("rid", "v1", "lookup"), 1, matrix, True)

    keys = KEYS[index]
    vals = VALUES[index]
    idx = np.lexsort(tuple(cols[c] for c in reversed(keys)))
    key_rows = np.column_stack([cols[c][idx] for c in keys])
    starts = np.r_[0, np.flatnonzero(np.any(key_rows[1:] != key_rows[:-1], axis=1)) + 1]
    n = np.diff(np.r_[starts, len(idx)])
    labels = key_rows[starts]
    a, b, c = (cols[x][idx] for x in ("v1", "v2", "v3"))

    def total(x):
        return np.add.reduceat(x, starts)

    def centered(x):
        return x - np.repeat(total(x) / n, n)

    if task in ("G1", "G2"):
        computed = [total(a)]
    elif task == "G3":
        computed = [total(a), total(c) / n]
    elif task == "G4":
        computed = [total(x) / n for x in (a, b, c)]
    elif task == "G5":
        computed = [total(a), total(b), total(c)]
    elif task == "G6":
        ordered = cols["v3"][np.lexsort((cols["v3"], cols["id5"], cols["id4"]))]
        med = (ordered[starts + n // 2] + ordered[starts + (n - 1) // 2]) / 2
        with np.errstate(divide="ignore", invalid="ignore"):
            sd = np.sqrt(total(centered(c) ** 2) / (n - 1))
        computed = [med, sd]
    elif task == "G7":
        computed = [np.maximum.reduceat(a, starts) - np.minimum.reduceat(b, starts)]
    elif task == "G8":
        # Ascending, to match the multiset normalization of the observed result.
        ordered = cols["v3"][np.lexsort((cols["v3"], cols["id6"]))]
        which = np.arange(len(ordered)) >= np.repeat(starts + n - 2, n)
        return Expected(("id6", "top"), 2, np.column_stack((key_rows[which], ordered[which])), True)
    elif task == "G9":
        x, y = centered(a), centered(b)
        with np.errstate(divide="ignore", invalid="ignore"):
            r2 = total(x * y) ** 2 / (total(x * x) * total(y * y))
        computed = [r2]
    elif task == "G10":
        computed = [total(c), n]
    else:
        raise ValueError("Unknown task")
    return Expected(
        (*keys, *vals),
        len(keys),
        np.column_stack([labels, *computed]),
        task not in ("G3", "G4", "G6", "G9"),
    )
