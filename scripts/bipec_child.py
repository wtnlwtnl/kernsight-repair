"""Run SAP's original CSV entry point in a Python 3.10 process."""

import hashlib
import io
import json
import logging
import platform
import sys
import time
from importlib.metadata import version
from pathlib import Path


def setup(folder, manifest):
    if not sys.flags.isolated or sys.version_info[:2] != (3, 10):
        raise RuntimeError("Use the isolated Python 3.10 environment")
    cfg = json.loads(manifest.read_text())
    for name, digest in cfg["sha256"].items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
            raise ValueError("BIPeC source has changed")
    for entry in cfg["environment"]:
        name, target = entry.split("==")
        if version(name) != target:
            raise RuntimeError("Incorrect dependency: " + name)
    logging.disable(logging.CRITICAL)
    sys.path.append(str(folder.resolve()))
    import bipec

    for name in ("bipec", "bayesian_detector", "log", "plot"):
        if Path(sys.modules[name].__file__).resolve() != (folder / (name + ".py")).resolve():
            raise RuntimeError("Different copy of published code")
    print(json.dumps({"python": platform.python_version(), **cfg}), flush=True)
    return bipec.DetectRegression(pen=10, log_odds_threshold=-5, window_size=80, chunk_size=400)


def singles(engine, data, arrivals):
    """Pass no future entries, even for min-max normalization."""
    channels = tuple(zip(*data, strict=True))
    points, errors = [], []
    constant, calls = 0, 0
    begin = time.perf_counter_ns()
    for col, v in enumerate(channels):
        for pos in arrivals:
            if not 16 <= pos < len(data):
                raise ValueError("Unexpected arrival index")
            prefix = v[: pos + 1]
            constant += int(max(prefix) == min(prefix))
            source = io.StringIO("ratio\n" + "".join(str(x) + "\n" for x in prefix))
            calls += 1
            try:
                at = engine.main(source, "ratio", False)
            except Exception as exc:  # noqa: BLE001 - archive every per-prefix library failure.
                errors.append([pos, col, type(exc).__name__])
                continue
            if at:
                values = [int(a) for a in at]
                if values != at:
                    raise ValueError("Invalid change location")
                points.append([pos, col, values])
    return {
        "points": points,
        "errors": errors,
        "constant": constant,
        "calls": calls,
        "ns": time.perf_counter_ns() - begin,
    }


def main():
    detector = setup(Path(sys.argv[1]), Path(sys.argv[2]))
    for line in sys.stdin:
        data, arrivals = json.loads(line)
        answer = singles(detector, data, arrivals)
        print(json.dumps(answer, allow_nan=False, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
