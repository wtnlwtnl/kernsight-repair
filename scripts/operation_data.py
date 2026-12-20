"""Derive Boolean timing events from ten operation columns, without extracting the ZIP."""

from __future__ import annotations

import argparse
import json
import zipfile
from collections import Counter
from pathlib import Path

import landscape_data as data
import landscape_trial as previous
import numpy as np
import pyarrow.compute as pc

NAME = "SQLite"
OPS = (
    "fillseq",
    "fillseqsync",
    "fillseqbatch",
    "fillrandom",
    "fillrandsync",
    "fillrandbatch",
    "overwrite",
    "overwritebatch",
    "readrandom",
    "readseq",
)
N = 10
DIMS = (2, 3)
PROFILES = ("equal", "normalized")
NO = -1


def panels(header):
    names = header[: len(data.GRID[NAME])]
    if (
        names[0] != "SQLITE_SECURE_DELETE"
        or tuple(header[len(names) : len(names) + len(OPS)]) != OPS
    ):
        raise ValueError("Unexpected option or operation layout")
    return names, {d: previous.draw(NAME, d, names) for d in DIMS}


def select(archive, member, header, keep):
    levels = data.factors(NAME)
    count = data.configuration_count(NAME)
    seen = np.zeros(count, np.int32)
    chosen = np.zeros((len(keep), len(OPS)), dtype=np.int64)
    identifiers = np.full(count, -1, dtype=np.int32)
    identifiers[keep] = np.arange(len(keep))
    widths = Counter()
    unknown = 0
    with archive.open(member) as stream:
        if stream.readline().decode("utf-8-sig").strip().split(",") != header:
            raise ValueError("Members have different fields")
        columns = header[: len(levels) + len(OPS)]
        for chunk in data.chunk_reader(stream, header, columns, widths):
            index = np.zeros(chunk.num_rows, np.int32)
            for j, factor in enumerate(levels):
                codes = pc.fill_null(pc.index_in(chunk.column(j), value_set=factor), -1).to_numpy()
                index *= len(factor)
                index += codes
            known = index >= 0
            unknown += int((~known).sum())
            np.add.at(seen, index[known], 1)
            records = identifiers[index[known]]
            active = known.copy()
            active[known] = records >= 0
            positions = records[records >= 0]
            for j, op in enumerate(OPS):
                chosen[positions, j] = data.number(pc.filter(chunk.column(op), active))
    if unknown or widths:
        raise ValueError("Layout or grid changed")
    chosen[seen[keep] != 1] = 0
    audit = {
        "member": member,
        "records": int(seen.sum()),
        "absent": int((seen == 0).sum()),
        "repeated": int((seen > 1).sum()),
        "invalid_by_operation": {
            name: int((chosen[:, j] <= 0).sum()) for j, name in enumerate(OPS)
        },
        "usable_selected": int(np.all(chosen > 0, axis=1).sum()),
    }
    return chosen, audit


def aggregate(values, profile):
    """Round scaled ratios by integer division only, using Python ints for large products."""
    if np.any(values <= 0) or values.shape[-1] != len(OPS):
        raise ValueError("Nonpositive or missing costs")
    if profile == "equal":
        if int(values.max()) * len(OPS) * 5 > np.iinfo(np.int64).max:
            raise ValueError("Cost range outside the supported grid")
        return values.sum(axis=-1)
    if profile != "normalized":
        raise ValueError("Unknown aggregation")
    ref = values[:, -1:, :]
    if int(values.max()) * 1000001 > np.iinfo(np.int64).max:
        values = values.astype(object)
    normalized = (values * 1000000 + ref // 2) // ref
    if int(normalized.max()) * len(OPS) * 5 > np.iinfo(np.int64).max:
        normalized = normalized.astype(object)
    return normalized.sum(axis=-1)


def masks(values, profile):
    """An entry of -1 misses even with no deadlines. Otherwise bits denote passed caps."""
    total = aggregate(values, profile)
    ok = (5 * total < 4 * total[:, :1]) & (2 * total <= 3 * total[:, -1:])
    allowed = 2 * values <= 3 * values[:, -1:, :]
    passed = (allowed * (1 << np.arange(len(OPS)))).sum(axis=-1)
    return np.where(ok, passed, NO).astype("<i2")


def derive(data_root, fetch):
    path = data.verify_source(data_root, NAME, fetch)
    with zipfile.ZipFile(path) as z:
        names = sorted(z.namelist())
        if len(names) != N:
            raise ValueError("Unexpected workloads")
        with z.open(names[0]) as stream:
            header = stream.readline().decode("utf-8-sig").strip().split(",")
        columns, draws = panels(header)
        keep = np.unique(np.concatenate([x.ravel() for x in draws.values()]))
        coord = {d: np.searchsorted(keep, v) for d, v in draws.items()}
        if not all(np.array_equal(keep[indices], draws[d]) for d, indices in coord.items()):
            raise ValueError("Incorrect row projection")
        batches = []
        audits = []
        for name in names:
            chosen, audit = select(z, name, header, keep)
            batches.append(chosen)
            audits.append(audit)
            print(name, audit["usable_selected"], len(keep), flush=True)
    matrix = np.stack(batches)
    usable = np.all(matrix > 0, axis=(0, 2))
    doc = {
        "sha256": data.SOURCES[NAME]["sha256"],
        "records": audits,
        "operations": list(OPS),
        "options": columns,
        "selected": len(keep),
        "common": int(usable.sum()),
        "complete": {},
    }
    answers = {}
    for d, vertices in coord.items():
        complete = usable[vertices].all(axis=1)
        index = np.flatnonzero(complete)
        doc["complete"][str(d)] = len(index)
        answers["draws" + str(d)] = index.astype("<i4")
        for profile in PROFILES:
            answers[profile + str(d)] = np.stack(
                [masks(x[vertices[index]], profile) for x in matrix], axis=-1
            )
    return doc, answers


def read(out):
    doc = json.loads((out / "operations.json").read_text())
    if (
        doc["sha256"] != data.SOURCES[NAME]["sha256"]
        or doc["operations"] != list(OPS)
        or len(doc["records"]) != N
    ):
        raise ValueError("Incorrect timing table identity")
    with np.load(out / "events.npz", allow_pickle=False) as f:
        events = {k: f[k] for k in f.files}
    for d in DIMS:
        idx = events["draws" + str(d)]
        if (
            idx.shape != (doc["complete"][str(d)],)
            or not np.all(idx[:-1] < idx[1:])
            or np.any(idx < 0)
            or np.any(idx >= previous.PROPOSALS)
        ):
            raise ValueError("Incomplete sample index")
        for profile in PROFILES:
            m = events[profile + str(d)]
            if (
                m.dtype != np.dtype("<i2")
                or m.shape != (len(idx), 1 << d, N)
                or np.any(m < NO)
                or np.any(m >= 1 << len(OPS))
                or np.any(m[:, 0, :] != NO)
            ):
                raise ValueError("Invalid events")
    return doc, events


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data/landscape"))
    cli.add_argument("--out", type=Path, default=Path("runs/operations"))
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--verify-source", action="store_true")
    args = cli.parse_args()
    doc, answers = derive(args.data, args.fetch)
    if not args.verify_source:
        args.out.mkdir(exist_ok=True, parents=True)
        with (args.out / "operations.json").open("x") as f:
            json.dump(doc, f, indent=2)
            f.write("\n")
        with (args.out / "events.npz").open("xb") as f:
            np.savez_compressed(f, **answers)
    meta, events = read(args.out)
    if (
        meta != doc
        or events.keys() != answers.keys()
        or any(not np.array_equal(events[k], a) for k, a in answers.items())
    ):
        raise ValueError("Timing data differ from source")
    print("Complete draws", meta["complete"])


if __name__ == "__main__":
    main()
