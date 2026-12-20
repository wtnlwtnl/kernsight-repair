"""Evaluate only the statistical module from a checked Apache Otava wheel."""

from __future__ import annotations

import hashlib
import json
import sys
import time
from importlib import metadata
from pathlib import Path


def verify():
    path = Path(__file__).resolve().parents[1] / "manifests/otava.json"
    expected = json.loads(path.read_text())
    dist = metadata.distribution("apache-otava")
    if dist.version != expected["version"] or any(
        metadata.version(p) != expected[p] for p in ("numpy", "scipy")
    ):
        raise ValueError("Unexpected comparison environment")
    for name, digest in expected["modules"].items():
        if hashlib.sha256(Path(dist.locate_file(name)).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Otava changed at {name}")


def run(values, compute):
    """Keep each eligible split and its forward relative change, never a future value."""
    import numpy as np

    data = np.asarray(values, dtype=np.float64)
    if data.ndim != 2 or not np.isfinite(data).all() or not (data > 0).all() or len(data) <= 16:
        raise ValueError("Expected finite positive ratios and at least one test position")
    scans = []
    start = time.perf_counter_ns()
    for end in range(17, len(data) + 1):
        for channel in range(data.shape[1]):
            points, _ = compute(data[:end, channel].copy())
            for cp in points:
                if cp.index >= 16:
                    scans.append(
                        [end - 1, channel, int(cp.index), float(cp.stats.forward_rel_change())]
                    )
    return {"points": scans, "ns": time.perf_counter_ns() - start}


def main():
    verify()
    from otava.analysis import compute_change_points

    for line in sys.stdin:
        data = json.loads(line)
        record = run(data, compute_change_points)
        print(json.dumps(record, allow_nan=False, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
