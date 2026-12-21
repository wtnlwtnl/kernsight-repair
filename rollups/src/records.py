"""Offline data loader with no external dependencies. One event at a time."""

from __future__ import annotations

import csv
import gzip
import hashlib
import math
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "archive"
X86 = "x86_64-unknown-linux-gnu"
ARM = "aarch64-unknown-linux-gnu"
PILOTS = {161458, 166004, 166114, 166152, 166230}
LATE = "2026-11-21"
DIMS = ("benchmark", "profile", "scenario", "target", "backend", "frontend_threads")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def rows(path):
    with path.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f)


def service_flag(a, b, barrier, noise=1.0):
    """Recalculate the snapshot Rust magnitude rule, without rounded percentages."""
    change = abs((b - a) / a)
    if change < barrier or change < 0.0001:
        return False
    level = (
        int(change >= 1.5 * barrier)
        + int(change >= 3 * barrier)
        + int(change * 100 / noise >= 0.2)
        + int(change * 100 / noise >= 1)
    )
    return level >= 2


class Obs(NamedTuple):
    a: int
    b: int
    relevant: bool
    barrier: float

    @property
    def shift(self):
        return (self.b - self.a) / self.a

    def hit(self, bp=0, sign=1):
        delta = sign * (self.b - self.a)
        return self.relevant and delta > 0 and 10000 * delta >= bp * self.a


@dataclass(frozen=True)
class Member:
    number: int
    churn: int
    tier: int
    same_diffstat: bool
    compiled: bool
    tests_only: bool = False


def member(d):
    tier = 0 if int(d["compiler_rs"]) else 1 if int(d["library_rs"]) else 2
    equal = all(d[k] == d["actual_" + k] for k in ("files", "added", "deleted"))
    return Member(
        int(d["member"]),
        int(d["added"]) + int(d["deleted"]),
        tier,
        equal,
        bool(d["version"]),
        d["tests_only"] == "1",
    )


@dataclass
class Event:
    pr: int
    row: dict
    cells: dict
    meta: list[Member]
    whole: dict[int, Obs]
    data: list[dict[int, Obs]]

    def flags(self, target=X86, bp=0, primary=False):
        return tuple(
            k
            for k, v in self.whole.items()
            if self.cells[k]["target"] == target
            and (not primary or self.cells[k]["category"] == "primary")
            and v.hit(bp)
        )

    def observed(self, i, k):
        obs = self.data[i].get(k)
        return obs if obs and obs.a == self.whole[k].a else None

    def common(self, keys):
        return tuple(
            k for k in keys if all(self.observed(i, k) is not None for i in range(len(self.meta)))
        )

    def bits(self, keys, bp=0, sign=1):
        hits = []
        unknown = []
        for i in range(len(self.meta)):
            h = u = 0
            for j, k in enumerate(keys):
                v = self.observed(i, k)
                if v is None:
                    u |= 1 << j
                elif v.hit(bp, sign):
                    h |= 1 << j
            hits.append(h)
            unknown.append(u)
        return hits, unknown

    def orders(self):
        idx = list(range(len(self.meta)))
        return {
            "roster": idx,
            "churn": sorted(idx, key=lambda i: -self.meta[i].churn),
            "path": sorted(idx, key=lambda i: (self.meta[i].tier, -self.meta[i].churn)),
        }


class Reader:
    def __init__(self, base=ARCHIVE, verify=True):
        self.base = Path(base)
        if verify:
            for line in (self.base / "SHA256SUMS").read_text().splitlines():
                h, name = line.split("  ")
                check(Path(name).name == name, "expected a filename")
                check(
                    hashlib.sha256((self.base / name).read_bytes()).hexdigest() == h,
                    f"archive checksum mismatch {name}",
                )
        self.events = {}
        self.members = {}
        self.variants = {}
        self.cells = {}
        for row in rows(self.base / "events.csv"):
            n = int(row["event"])
            check(n not in self.events, "duplicate rollup")
            self.events[n] = row
            self.members[n] = {}
        for row in rows(self.base / "members.csv"):
            n = int(row["event"])
            m = int(row["member"])
            check(len(self.members[n]) + 1 == int(row["position"]), "roster order")
            check(n != m and m not in self.members[n], "duplicate member")
            self.members[n][m] = row
        for n in self.events:
            check(len(self.members[n]) == int(self.events[n]["size"]), "member count")
        for row in rows(self.base / "comparisons.csv"):
            n, m = int(row["event"]), int(row["variant"])
            check((n, m) not in self.variants, "duplicate variant")
            if n in self.events:
                ref = self.events[n] if n == m else self.members[n][m]
                check(
                    row["base"] == self.events[n]["base"] and row["version"] == ref["version"],
                    "unmatched comparison SHA",
                )
            if row["status"] == "ok":
                check(row["contiguous"] == "1" and int(row["service_pr"]) == m, "service metadata")
                if n != m:
                    check(self.members[n][m]["verified_parent_and_title"] == "1", "git audit")
            self.variants[n, m] = row
        for row in rows(self.base / "cells.csv"):
            i = int(row["cell"])
            check(i not in self.cells, "duplicate cell")
            self.cells[i] = row
        check(
            len(self.cells) == len({tuple(x[d] for d in DIMS) for x in self.cells.values()}),
            "colliding measured configurations",
        )

    def grouped(self):
        seen = set()
        with gzip.open(self.base / "instructions.csv.gz", "rt", encoding="ascii", newline="") as f:
            reader = csv.reader(f)
            check(
                next(reader) == "event variant cell base value relevant threshold".split(), "schema"
            )
            for n, pairs in groupby(reader, key=lambda r: int(r[0])):
                dataset = {}
                for m, values in groupby(pairs, key=lambda r: int(r[1])):
                    meta = self.variants[n, m]
                    check((n, m) not in seen, "split comparison")
                    seen.add((n, m))
                    parsed = {}
                    for _, _, key, base, value, flag, t in values:
                        cid = int(key)
                        check(cid in self.cells and cid not in parsed, "configuration")
                        obs = Obs(int(base), int(value), flag == "1", float(t))
                        check(
                            min(obs.a, obs.b) > 0
                            and math.isfinite(obs.barrier)
                            and obs.barrier >= 0
                            and flag in {"0", "1"},
                            "invalid performance row",
                        )
                        check(
                            service_flag(obs.a, obs.b, obs.barrier) == obs.relevant, "relevance rule"
                        )
                        parsed[cid] = obs
                    check(len(parsed) == int(meta["n_cells"]), "comparison row count")
                    if meta["status"] == "ok":
                        dataset[m] = parsed
                yield n, dataset
        check(seen == {k for k, v in self.variants.items() if int(v["n_cells"])}, "absent comparison")

    def cohort(self):
        seen = set()
        for n, data in self.grouped():
            if n not in self.events:
                continue
            check(n not in seen and n in data, "missing or split bundle")
            seen.add(n)
            meta = [member(d) for d in self.members[n].values()]
            yield Event(
                n, self.events[n], self.cells, meta, data[n], [data.get(m.number, {}) for m in meta]
            )
        check(set(self.events) == seen, "incomplete cohort")
