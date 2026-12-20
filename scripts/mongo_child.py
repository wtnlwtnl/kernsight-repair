"""Use the checked public Otava function, with per-prefix failure records."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path


def run(data, arrivals, compute):
    import numpy as np

    x = np.asarray(data, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] != 1 or any(not 16 <= i < len(x) for i in arrivals):
        raise ValueError("Invalid series")
    x = x[:, 0]
    points, forward, errors = [], [], []
    start = time.perf_counter_ns()
    for pos in arrivals:
        try:
            changes, _ = compute(x[: pos + 1].copy())
        except Exception as exc:  # noqa: BLE001 - record every exception and keep the denominator.
            errors.append([pos, 0, type(exc).__name__])
            continue
        if changes:
            points.append([pos, 0, [int(cp.index) for cp in changes]])
            forward.append([pos, [float(cp.stats.forward_rel_change()) for cp in changes]])
    elapsed = time.perf_counter_ns() - start
    return {
        "points": points,
        "forward": forward,
        "errors": errors,
        "ns": elapsed,
        "calls": len(arrivals),
        "constant": sum(int((x[: pos + 1] == x[0]).all()) for pos in arrivals),
    }


def main():
    if not sys.flags.isolated:
        raise RuntimeError("Use the isolated checked Otava environment")
    sys.path.append(str(Path(__file__).resolve().parent))
    import otava_worker

    otava_worker.verify()
    from otava.analysis import compute_change_points

    print(json.dumps({"python": sys.version.split()[0]}), flush=True)
    for line in sys.stdin:
        data, arrivals = json.loads(line)
        print(
            json.dumps(
                run(data, arrivals, compute_change_points), allow_nan=False, separators=(",", ":")
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
