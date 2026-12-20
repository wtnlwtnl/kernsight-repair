"""Collect suite and test times from the same unmodified CTest invocation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import time
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET

if __package__:
    from . import ctest_build as build
else:
    import ctest_build as build

MARK = b"\n--- BEGIN LOCAL CTEST RESULTS ---\n"
CMD = "ctest --output-on-failure --output-junit /tmp/out.xml\nstatus=$?\nprintf '\\n--- BEGIN LOCAL CTEST RESULTS ---\\n'\ncat /tmp/out.xml\nexit $status\n"
TIMEOUT = 360
SEC = 10**9


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stamp():
    return {f.name: build.digest(f) for f in [Path(__file__), Path(build.__file__), build.MANIFEST]}


def observe(raw, label):
    if raw.count(MARK) != 1:
        raise ValueError("No unique result attachment")
    summary, xml = raw.split(MARK)
    if b"<!DOCTYPE" in xml or len(xml) > 40 * 2**20:
        raise ValueError("Unexpected XML content")
    tree = ET.fromstring(xml)
    if tree.tag != "testsuite" or any(
        int(tree.attrib.get(k, "0")) for k in ("failures", "disabled", "errors", "skipped")
    ):
        raise ValueError("Suite reported a missing or failing test")
    tests = tree.findall("testcase")
    names = [it.attrib["name"] for it in tests]
    if not names or len(names) != len(set(names)) or len(names) != int(tree.attrib["tests"]):
        raise ValueError("Empty, missing or duplicated CTest item")
    if any(
        it.attrib["status"] != "run"
        or it.find("failure") is not None
        or it.find("skipped") is not None
        for it in tests
    ):
        raise ValueError("Required success for each test")
    totals = re.findall(rb"Total Test time \(real\)\s*=\s*([0-9.]+)\s*sec", summary)
    if len(totals) != 1:
        raise ValueError("Expected one CTest real time")
    total = int(SEC * Decimal(totals[0].decode()))
    if label in names:
        # The displayed seconds follow the same CTest precision as the source archive.
        pattern = (
            rb"(?m)^\s*\d+/\d+\s+Test\s+#\d+:\s+"
            + re.escape(label.encode())
            + rb"\s+.*?Passed\s+([0-9.]+)\s+sec\s*$"
        )
        chosen = re.findall(pattern, summary)
        if len(chosen) != 1:
            raise ValueError("Expected one timing for " + label)
        t = int(SEC * Decimal(chosen[0].decode()))
        method = "CTest"
        host = label
    else:
        entries = []
        pattern = r"(?m)^\[\s*OK\s*\]\s+" + re.escape(label) + r"\s+\((\d+)\s*ms\)\s*$"
        for item in tests:
            hits = re.findall(pattern, item.findtext("system-out", ""))
            entries.extend((item.attrib["name"], int(x) * 10**6) for x in hits)
        if len(entries) != 1:
            raise ValueError("Expected one inner timing for " + label)
        host, t = entries[0]
        method = "inner"
    if not 0 < t <= total:
        raise ValueError("Nonpositive or inconsistent measurement")
    return {
        "suite_ns": total,
        "test_ns": t,
        "label": label,
        "method": method,
        "host": host,
        "roster": names,
    }


def executables(folder):
    # The build directory is bound read-only during the invocation.
    return {
        str(p.relative_to(folder)): build.digest(p)
        for p in sorted(folder.rglob("*"))
        if p.is_file() and not p.is_symlink() and os.access(p, os.X_OK)
    }


def run(work, key, side, *, keep=None):
    token = key + "-" + side
    p = work / token
    setup = json.loads((p / "build.json").read_bytes())
    if not setup["ok"] or setup["token"] != token:
        raise ValueError("No usable build for " + token)
    (p / "build/Testing").mkdir(exist_ok=True)
    cmd = build.launch(work, token, ["/bin/sh", "-c", CMD], dependency=key == "pool")
    label = build.CASES[build.KEYS.index(key)][-1]
    result = {"side": side, "key": key, "ok": False}
    t = time.monotonic_ns()
    try:
        r = subprocess.run(
            cmd,
            env=build.variables(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=TIMEOUT,
        )
        code = r.returncode
        b = r.stdout
    except subprocess.TimeoutExpired as exc:
        b = exc.stdout or b""
        code = "timeout"
    result.update(wall_ns=time.monotonic_ns() - t, code=code, output_sha256=sha(b))
    if keep:
        with keep.open("xb") as f:
            f.write(b)
    try:
        if code != 0:
            raise ValueError("CTest did not complete successfully")
        result.update(observe(b, label))
        result["ok"] = True
    except (ValueError, KeyError, ArithmeticError, ET.ParseError) as e:
        result["failure"] = str(e)
        text = b.split(MARK)[0].decode(errors="replace").splitlines()
        result["tail"] = [x[:160] for x in text[-10:]]
    return result


def ready(work, key, side, folder, attempt):
    token = key + "-" + side
    p = work / token
    (folder / "preflight").mkdir(parents=True, exist_ok=True)
    rec = folder / "preflight" / (token + "-" + attempt + ".json")
    if rec.exists():
        raise FileExistsError(rec)
    meta = {
        "sources": stamp(),
        "build": json.loads((p / "build.json").read_bytes()),
        "executables": executables(p / "build"),
        "cpu": sorted(os.sched_getaffinity(0)),
    }
    print("Checking", token, flush=True)
    meta["record"] = run(work, key, side, keep=rec.with_suffix(".log"))
    with rec.open("x") as f:
        f.write(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    r = meta["record"]
    print(
        token,
        "items",
        len(r.get("roster", [])),
        {k: r[k] for k in r if k not in ("roster", "output_sha256")},
        flush=True,
    )
    return r["ok"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=Path("runs/ctest/build"))
    parser.add_argument("--out", type=Path, default=Path("runs/ctest"))
    parser.add_argument("--case", choices=build.KEYS, required=True)
    parser.add_argument("--sides", nargs="+", choices=build.SIDES, default=build.SIDES)
    parser.add_argument("--attempt", default="1")
    args = parser.parse_args()
    if not args.attempt.isdecimal() or len(os.sched_getaffinity(0)) != 1:
        raise ValueError("Use a numbered attempt and one pinned CPU")
    completed = [ready(args.work, args.case, v, args.out, args.attempt) for v in args.sides]
    if not all(completed):
        raise SystemExit("Not ready")
