"""Prepare the standard-library local experiment as a plain executable ZIP."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "examples/kernsight-lab.zip"
MODULES = (
    "__init__",
    "contracts",
    "deadline_trial",
    "deadlines",
    "experiment",
    "explain",
    "grades",
    "index_demo",
    "immediate",
    "local_lab",
    "minimal",
    "necessity",
    "neutral",
    "order_game",
    "order_range",
    "order_rule",
    "ordering",
    "pairing",
    "pilot",
    "priority",
    "ranges",
    "rank_alarm",
    "resources",
    "shadow",
    "serial",
    "verification",
)


def sources():
    lab = ROOT / "examples/lab"
    inputs = {
        f"kernsight/{name}.py": (ROOT / "kernsight" / f"{name}.py").read_bytes() for name in MODULES
    }
    inputs.update(
        {
            "__main__.py": b"from kernsight.local_lab import main\nmain(bundled=True)\n",
            "kernsight/receipt.json": (lab / "receipt.json").read_bytes(),
            "kernsight/ordered.json": (lab / "ordered.json").read_bytes(),
            "kernsight/serial.json": (lab / "serial.json").read_bytes(),
            "README.md": (lab / "README.md").read_bytes(),
        }
    )
    inputs["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(blob).hexdigest()}  {key}\n" for key, blob in sorted(inputs.items())
    ).encode()
    return inputs


def make(dest):
    with ZipFile(dest, "x") as z:
        for name, data in sorted(sources().items()):
            z.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED, compresslevel=9)


def check(src, *, live=False):
    with ZipFile(src) as z:
        inputs = sources()
        if sorted(inputs) != sorted(z.namelist()) or any(z.read(k) != v for k, v in inputs.items()):
            raise ValueError("ZIP does not match source and records")
    with tempfile.TemporaryDirectory() as tmp:

        def invoke(*parts):
            result = subprocess.run(
                [sys.executable, "-I", "-S", str(src.resolve()), *parts],
                check=True,
                cwd=tmp,
                stdout=subprocess.PIPE,
                timeout=120,
            )
            return json.loads(result.stdout)

        for extra in ([], ["--ordered"]):
            for key, expected in [
                ("none", ["order_index"]),
                ("returns", ["order_index", "return_index"]),
            ]:
                demo = invoke("sample", *extra, "--protect", key)
                if demo["suggested_edits"] != expected or not demo["replayed"] or demo["executed"]:
                    raise ValueError(demo)
        veto = invoke("sample", "--serial", "--opposite")
        if (
            veto["suggested_edits"]
            or veto["confirmation"]["minimum_with_validity"] != 4
            or veto["required_votes"] != 11
            or veto["decision_executions"] != 64
        ):
            raise ValueError("Different reversal receipt")
        if list(Path(tmp).iterdir()):
            raise ValueError("Reading a sample wrote files")
        if live:
            for mode, detector in (
                ("--ordered", "two"),
                ("--prune", "two"),
                ("--prune", "three"),
                ("--prune", "rank"),
                ("--prune", "paired"),
                ("--opposite", "serial"),
                ("--radius-bp", "serial-range"),
                ("--radius-bp", "serial-priority"),
                ("--skip-idle", "serial-priority"),
                ("--immediate", "serial-range"),
            ):
                path = mode[2:] + detector + ".json"
                first = invoke(
                    "lab",
                    mode,
                    *(["500"] if mode == "--radius-bp" else []),
                    *(["--priority-bp", "500"] if detector == "serial-priority" else []),
                    "--detector",
                    detector,
                    "--save",
                    path,
                    "--protect",
                    "returns",
                )
                replay = invoke(
                    "receipt",
                    path,
                    "--protect",
                    "returns",
                    *(["--opposite"] if detector == "serial" else []),
                    *(["--radius-bp", "500"] if mode == "--radius-bp" else []),
                )
                for k in ("status", "suggested_edits", "scope", "decision_executions"):
                    if first[k] != replay[k]:
                        raise ValueError(f"Disagreement for {k}")
                if mode == "--immediate" and (
                    not first["immediate_release"]
                    or first["signed_alarm"] != replay["signed_alarm"]
                ):
                    raise ValueError("Changed immediate schedule")
                if mode == "--skip-idle" and (
                    not first["skip_idle"] or first["signed_alarm"] != replay["signed_alarm"]
                ):
                    raise ValueError("Different evidence for the signed signal")
                if detector == "serial-priority" and not (
                    first["priority_bp"] == replay["priority_bp"] == 500
                ):
                    raise ValueError("Changed priority")
                if detector in ("paired", "serial", "serial-range", "serial-priority"):
                    for field in (
                        "monitoring_executions",
                        "required_votes",
                        "confirmation_requests",
                    ):
                        if first.get(field) != replay.get(field):
                            raise ValueError(f"Disagreement for {field}")
                print(mode, detector, replay["status"], replay["decision_executions"])
    print("Validated included actions for all three records under isolated Python.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        make(args.out)
    check(args.out, live=args.live)
