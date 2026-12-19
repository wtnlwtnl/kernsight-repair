"""Streaming audit of published ISSTA benchmark tables. Never extract or execute archives."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import zipfile
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import requests
from pyarrow import csv

SPEC = Path(__file__).resolve().parents[1] / "manifests/landscape.json"
PUBLIC = json.loads(SPEC.read_text())
SOURCES = PUBLIC["archives"]
URL = "https://drive.usercontent.google.com/download"
DATA = Path("data/landscape")
GRID = {
    "LLVM": [(0, 1)] * 20,
    "SQLite": [(0, 1), range(4)]
    + [(0, 1)] * 11
    + [(0, 1, 2), (0, 5096, 10240), (0, 1), (0, 2048, 8192), (0, 1)],
    "Apache": [
        ("http data", "nntp none"),
        ("Off", "On"),
        (5, 100, 1000),
        (0, 100, 1000),
        (5, 60, 600),
        (0, 1000, 10000),
        (0, 2048, 1048576),
        (160, 400, 1000, 3000),
        (50, 250, 500),
        (20, 75, 250),
        (16, 64, 128),
        (1, 3, 10),
        (64, 100, 200),
        (10, 25, 200),
        (1, 2),
    ],
}
MEASURE = {"LLVM": "run_time", "SQLite": "fillseq", "Apache": "Request_per_second"}
SCALE = 1_000_000


class LargeArchive(HTMLParser):
    """Parse the public large-file download form only at the fixed data endpoint."""

    def __init__(self):
        super().__init__()
        self.fields = {}
        self.selected = False

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "form":
            self.selected = fields.get("id") == "download-form" and fields.get("action") == URL
        if (
            self.selected
            and tag == "input"
            and fields.get("type") == "hidden"
            and fields.get("name") in ("id", "export", "confirm", "uuid", "at")
        ):
            self.fields[fields["name"]] = fields.get("value", "")

    def handle_endtag(self, tag):
        if tag == "form":
            self.selected = False


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024**2), b""):
            h.update(block)
    return h.hexdigest()


def download(path, record):
    partial = path.with_suffix(".download")
    path.parent.mkdir(parents=True, exist_ok=True)

    def save(response):
        expected = record["bytes"]
        if response.headers.get("Content-Type", "").startswith("text/"):
            raise ValueError("Missing archive. Use the published folder listed in the manifest")
        with partial.open("xb") as f:
            for block in response.iter_content(1024**2):
                if len(block) + f.tell() > expected:
                    raise ValueError("Oversized response")
                f.write(block)
        if partial.stat().st_size != expected or digest(partial) != record["sha256"]:
            raise ValueError("Archive is incomplete or changed")
        partial.rename(path)

    with requests.Session() as session:
        params = {"id": record["file"], "export": "download"}
        with session.get(URL, params=params, stream=True, timeout=100) as result:
            result.raise_for_status()
            if "text/html" not in result.headers.get("Content-Type", ""):
                save(result)
                return
            form = LargeArchive()
            page = result.text
            form.feed(page)
            if (
                "is too large" not in page
                or form.fields.get("id") != params["id"]
                or form.fields.get("export") != "download"
                or "confirm" not in form.fields
            ):
                raise ValueError("Unexpected download page")
        with session.get(URL, params=form.fields, stream=True, timeout=100) as result:
            result.raise_for_status()
            save(result)


def verify_source(root, name, fetch):
    record = SOURCES[name]
    path = root / (name + ".zip")
    if not path.exists() and fetch:
        download(path, record)
    if not path.exists():
        raise FileNotFoundError(
            f"Use --fetch for {path.name} or place the published file under {root}"
        )
    if path.stat().st_size != record["bytes"] or digest(path) != record["sha256"]:
        raise ValueError(f"Unrecognized {path.name}")
    return path


def configuration_count(name):
    return math.prod(len(values) for values in GRID[name])


def factors(name):
    values = [pa.array([str(t) for t in levels]) for levels in GRID[name]]
    if math.prod(len(v) for v in values) > 2**31 - 1:
        raise ValueError("Expected a modest finite domain")
    return values


def parse_options(name, header, member):
    n = len(GRID[name])
    if header[n] != MEASURE[name] or len(set(header)) != len(header):
        raise ValueError(f"Unexpected metric layout in {member}")
    # gemm includes an extra leading row index. The Apache archive inserts
    # five zero fields between option and output columns.
    if name == "LLVM" and member.endswith("/gemm.csv"):
        return ["_index", *header]
    if name == "Apache":
        return [*header[:n], *(f"_pad{i}" for i in range(5)), *header[n:]]
    return header


def chunk_reader(source, columns, include, bad):
    def reject(row):
        bad[row.actual_columns] += 1
        return "skip"

    return csv.open_csv(
        source,
        read_options=csv.ReadOptions(
            column_names=columns, block_size=4 * 1024 * 1024, use_threads=False
        ),
        parse_options=csv.ParseOptions(invalid_row_handler=reject),
        convert_options=csv.ConvertOptions(
            column_types=dict.fromkeys(include, pa.string()),
            include_columns=include,
            strings_can_be_null=False,
        ),
    )


def number(col):
    # Exact integer encoding with <=6 fractional digits. Reject finer or
    # unsupported values rather than round into a different threshold.
    ok = pc.match_substring_regex(col, r"^[0-9]+([.][0-9]{1,6})?$")
    x = pc.cast(pc.if_else(ok, col, "0"), pa.float64()).to_numpy()
    valid = (x > 0) & (x < 1.0e8)
    v = np.where(valid, x, 0)
    y = np.rint(v * SCALE)
    if np.any(np.abs(y - v * SCALE) > 0.1):
        raise ValueError("Cannot safely encode this decimal")
    return y.astype(np.int64)


def read_member(archive, member, name):
    n = configuration_count(name)
    f = factors(name)
    seen = np.zeros(n, dtype="int32")
    stored = np.zeros(n, dtype="int64")
    incorrect_width = Counter()
    audit = Counter()
    first = 0
    with archive.open(member) as stream:
        header = stream.readline().decode("utf-8-sig").strip().split(",")
        options = header[: len(f)]
        columns = parse_options(name, header, member)
        extra = [x for x in columns if x.startswith("_pad") or x == "_index"]
        if name == "Apache":
            extra += ["Time_per_request", "Time_per_request_cc"]
        required = options + [MEASURE[name], *extra]
        for chunk in chunk_reader(stream, columns, required, incorrect_width):
            count = chunk.num_rows
            idx = np.zeros(count, dtype=np.int32)
            active = np.ones(count, dtype=bool)
            for j, levels in enumerate(f):
                val = pc.fill_null(pc.index_in(chunk.column(j), value_set=levels), -1).to_numpy()
                active &= val >= 0
                idx *= len(levels)
                idx += val
            if "_index" in extra:
                sequence = pc.cast(chunk.column("_index"), pa.int64()).to_numpy()
                if not np.array_equal(sequence, np.arange(first, first + count)):
                    raise ValueError("Nonsequential extra column in gemm")
            first += count
            cost = number(chunk.column(MEASURE[name]))
            known = active.copy()
            if name == "Apache":
                for t in range(5):
                    active &= pc.equal(chunk.column(f"_pad{t}"), "0").to_numpy(zero_copy_only=False)
                audit["padding_conflicts"] += int((known & ~active).sum())
                latency = number(chunk.column("Time_per_request")).astype(float) / SCALE
                per_request = number(chunk.column("Time_per_request_cc")).astype(float) / SCALE
                concurrency = int(member.split("/")[-1].split("_")[1])
                rps = cost / SCALE
                # The two ApacheBench outputs in milliseconds should be
                # reciprocal to throughput, allowing display precision.
                correct = (
                    np.abs(rps * latency - 1000 * concurrency)
                    <= 0.01 * 1000 * concurrency + rps * 0.0005
                ) & (np.abs(rps * per_request - 1000) <= 10 + rps * 0.0005)
                audit["unit_conflicts"] += int((active & (cost > 0) & ~correct).sum())
                active &= correct
            audit["unrecognized_options"] += int((~known).sum())
            audit["nonpositive_or_parse"] += int((cost == 0).sum())
            np.add.at(seen, idx[known], 1)
            stored[idx[active]] = cost[active]
    stored[seen != 1] = 0
    audit.update(
        rows=first + sum(incorrect_width.values()),
        absent=int((seen == 0).sum()),
        multiple=int((seen > 1).sum()),
        usable=int((stored > 0).sum()),
    )
    info = {
        "member": member,
        **dict(audit),
        "wrong_width": {str(k): v for k, v in incorrect_width.items()},
    }
    return options, stored, info


def revision():
    return digest(Path(__file__)) + ":" + digest(SPEC)


def build(source, name, out):
    out.mkdir(exist_ok=True, parents=True)
    cache = out / (name + ".npy")
    index = out / (name + ".json")
    if cache.exists() or index.exists():
        raise FileExistsError("Use a new cache directory")
    options = None
    records = []
    with zipfile.ZipFile(source) as archive:
        entries = sorted(archive.namelist())
        if (
            len(set(entries)) != SOURCES[name]["members"]
            or len(set(entries)) != len(entries)
            or any(
                not m.endswith(".csv") or archive.getinfo(m).file_size > 700_000_000
                for m in entries
            )
        ):
            raise ValueError("Unexpected contents")
        costs = np.lib.format.open_memmap(
            cache, "w+", dtype="<i8", shape=(len(entries), configuration_count(name))
        )
        for j, member in enumerate(entries):
            columns, values, info = read_member(archive, member, name)
            if options is not None and options != columns:
                raise ValueError("Changed order of configuration options")
            options = columns
            costs[j] = values
            costs.flush()
            records.append(info)
            print(
                name,
                member,
                "rows",
                info["rows"],
                "usable",
                info["usable"],
                "unrecognized",
                info["unrecognized_options"],
                "bad measure",
                info["nonpositive_or_parse"],
                flush=True,
            )
        common = np.ones(costs.shape[1], dtype=bool)
        for row in costs:
            common &= row > 0
        del costs
    description = {
        "version": revision(),
        "name": name,
        "metric": MEASURE[name],
        "scale": SCALE,
        "options": options,
        "records": records,
        "common": int(common.sum()),
        "sha256": digest(cache),
    }
    index.write_text(json.dumps(description, indent=2, allow_nan=False) + "\n")
    return description


def cached(folder, system):
    file = folder / (system + ".npy")
    meta = json.loads((folder / (system + ".json")).read_text())
    if meta["version"] != revision() or meta["name"] != system or meta["sha256"] != digest(file):
        raise ValueError("Stale or changed performance matrix")
    a = np.load(file, mmap_mode="r", allow_pickle=False)
    if a.shape != (SOURCES[system]["members"], configuration_count(system)) or a.dtype != np.dtype(
        "<i8"
    ):
        raise ValueError("Different cache dimensions")
    return a, meta


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--out", type=Path, default=Path("runs/landscape-cache"))
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--systems", nargs="+", choices=tuple(GRID), default=list(GRID))
    p.add_argument("--resume", action="store_true")
    args = p.parse_args()
    for system in args.systems:
        file = verify_source(args.data, system, args.fetch)
        if args.resume and (args.out / (system + ".json")).is_file():
            _, report = cached(args.out, system)
        else:
            report = build(file, system, args.out)
        print(system, "common", report["common"], flush=True)


if __name__ == "__main__":
    main()
