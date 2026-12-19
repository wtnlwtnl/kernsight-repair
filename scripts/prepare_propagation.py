"""Stream archived telemetry to per-case prefix measurements. Never run bundled programs."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import tarfile
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from kernsight.propagation import COLUMNS, collect

SOURCE = Path(__file__).resolve().parents[1] / "manifests" / "propagation.json"
SAMPLE = "reproduction/data/rcabench-platform-v2/data/rcabench/"
FIELDS = {
    "metrics": ["time", "service_name", "metric", "value"],
    "logs": ["time", "service_name", "message"],
    "traces": [
        "time",
        "service_name",
        "trace_id",
        "span_id",
        "parent_span_id",
        "duration",
        "attr.span_kind",
        "attr.http.request.method",
        "attr.status_code",
        "attr.http.response.status_code",
    ],
}
WANTED = {f"{period}_{source}.parquet" for period in ("normal", "abnormal") for source in FIELDS}
WANTED.update(("injection.json", "env.json"))


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            sha.update(chunk)
    return sha.hexdigest()


def records(archive, sample):
    """Parse contiguous case directories. Only inspect the eight named files."""
    batch = {}
    seen = set()
    last = None
    with tarfile.open(archive, mode="r|gz", bufsize=1 << 20) as stream:
        for member in stream:
            if not member.isfile():
                continue
            name = member.name.removeprefix("./")
            if sample:
                if SAMPLE not in name:
                    continue
                name = name.split(SAMPLE, 1)[1]
            parts = name.split("/")
            if len(parts) != 2 or parts[1] not in WANTED:
                continue
            folder, file = parts
            if folder != last:
                if folder in seen:
                    raise ValueError("Recurrent archive directory")
                if last is not None:
                    yield last, batch
                last = folder
                seen.add(folder)
                batch = {}
            if file in batch or not 0 < member.size <= 512 * (1 << 20):
                raise ValueError("Unexpected count or size for input")
            batch[file] = stream.extractfile(member).read()
    if last is not None:
        yield last, batch


def read_source(record, key):
    tables = []
    for part in ("normal", "abnormal"):
        with pq.ParquetFile(io.BytesIO(record[f"{part}_{key}.parquet"])) as pf:
            # A null HTTP column is sometimes absent on an entire partition.
            frame = pf.read(columns=FIELDS[key], use_threads=False).to_pandas(use_threads=False)
            for name in set(FIELDS[key]) - set(frame):
                if not name.startswith("attr."):
                    raise ValueError(f"Required column {name} missing")
                frame[name] = None
            tables.append(frame)
    return pd.concat(tables, ignore_index=True)


def inputs(record):
    """No file name or injection metadata crosses the measurement boundary."""
    return collect(*(read_source(record, k) for k in ("metrics", "logs", "traces")))


def truth(record):
    labels = json.loads(record["injection.json"])
    clock = json.loads(record["env.json"])
    causes = sorted(set(labels["ground_truth"]["service"]))
    if not causes or not all(isinstance(k, str) and len(k) > 0 for k in causes):
        raise ValueError("No ground truth, keep this case in the recovery queue")
    return {
        "onset": int(pd.Timestamp(labels["start_time"]).timestamp()),
        "end": int(pd.Timestamp(labels["end_time"]).timestamp()),
        "type_id": int(labels["fault_type"]),
        "targets": causes,
        "split": int(clock["ABNORMAL_START"]),
        "normal_start": int(clock["NORMAL_START"]),
    }


def build(archive, sample, out, resume=False):
    out.mkdir(exist_ok=True, parents=True)
    if (out / "index.json").exists():
        raise FileExistsError("A cache already exists. Choose a new output path.")
    started = time.monotonic()
    info = json.loads(SOURCE.read_text())["sample" if sample else "full"]
    if archive.stat().st_size != info["bytes"] or digest(archive) != info["sha256"]:
        raise ValueError("Snapshot must match the published checksum and manifest")
    index = []
    for i, (folder, payload) in enumerate(records(archive, sample)):
        missing = WANTED - set(payload)
        if missing:
            raise ValueError(f"Record {i} lacks {sorted(missing)}")
        dest = out / f"{i:05}.npz"
        partial = dest.with_suffix(".partial")
        meta = dest.with_suffix(".json")
        ident = hashlib.sha256(folder.encode()).hexdigest()
        if resume and meta.exists() and dest.exists():
            entry = json.loads(meta.read_text())
            if (
                entry["sha256"] != digest(dest)
                or entry["id"] != ident
                or entry["archive"] != info["sha256"]
                or entry["source"] != source_version()
            ):
                raise ValueError("Resume requires matching inputs and extractor")
        else:
            rec = inputs(payload)
            with partial.open("wb") as file:
                np.savez_compressed(file, values=rec.values, services=np.asarray(rec.services))
            os.replace(partial, dest)
            entry = {
                "id": ident,
                "index": i,
                "file": dest.name,
                "start": rec.start,
                "report": rec.diagnostics,
                "sha256": digest(dest),
                "source": source_version(),
                "archive": info["sha256"],
                **truth(payload),
            }
            meta.write_text(json.dumps(entry) + "\n")
        index.append(entry)
        if (i + 1) % 25 == 0 or i < 3:
            print(i + 1, "records", round(time.monotonic() - started, 2), "seconds", flush=True)
    if len(index) != info["records"]:
        raise ValueError(f"Found {len(index)} records. Check archive coverage.")
    (out / "index.json").write_text(
        json.dumps({"sample": sample, "columns": COLUMNS, "records": index}, indent=2) + "\n"
    )
    print("Prepared", len(index), "records", round(time.monotonic() - started, 2), "seconds")


def source_version():
    return digest(Path(__file__)) + digest(SOURCE.parents[1] / "kernsight" / "propagation.py")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/rcabench"))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--sample", action="store_true", help="Ten-case extraction check only")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    spec = json.loads(SOURCE.read_text())["sample" if args.sample else "full"]
    out = args.out or Path("runs/propagation-sample" if args.sample else "runs/propagation-input")
    build(args.data / spec["name"], args.sample, out, args.resume)
