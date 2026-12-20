"""Capture upstream CPython regression tests apart from measured requests."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

import language_build as build
import language_data as data
import language_trial as trial

TIMEOUT = 600
RAN = re.compile(r"^Ran (\d+) tests? in ", re.MULTILINE)
FAILED = re.compile(r"^(?:FAIL|ERROR): (.+)$", re.MULTILINE)
NAMED = re.compile(r"^(test\S* \([^\n]*?\)) \.\.\. ok\s*$", re.MULTILINE)
SKIP = re.compile(r"^test\S* \([^\n]*?\) \.\.\. skipped ", re.MULTILINE)


def commands(doc):
    for role in data.CTYPES:
        yield "test_ctypes", role, "ctypes"
    for arm, h in sorted(doc["patches"]["tar"].items()):
        yield "test_tarfile", arm, h


def measure(cache, name, arm):
    cmd, env = trial.child_command(
        cache, {"mode": "ctypes" if name == "test_ctypes" else "package"}, arm
    )
    if name == "test_tarfile":
        with tempfile.TemporaryDirectory() as root:
            return run_suite(accounts(cmd, Path(root)), env, name)
    return run_suite(cmd, env, name)


def accounts(cmd, root):
    """NumericOwnerTest looks up UID/GID 0 while importing test_tarfile."""
    passwd = root / "passwd"
    group = root / "group"
    passwd.write_text(
        f"root:x:0:0:root:/tmp:/bin/sh\nrunner:x:{os.getuid()}:{os.getgid()}:runner:/tmp:/bin/sh\n"
    )
    group.write_text(f"root:x:0:\nrunner:x:{os.getgid()}:\n")
    insert = cmd.index("--")
    return [
        *cmd[:insert],
        "--ro-bind",
        passwd,
        "/etc/passwd",
        "--ro-bind",
        group,
        "/etc/group",
        *cmd[insert:],
    ]


def run_suite(cmd, env, name):
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [*cmd, "tests", name],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=TIMEOUT,
            check=False,
        )
        raw, code = proc.stdout, proc.returncode
    except subprocess.TimeoutExpired as e:
        raw, code = e.stdout or b"", None
    return {"code": code, "log": raw.decode("utf8", "replace"), "elapsed": time.monotonic() - start}


def analyze(name, expected, record):
    text = record["log"]
    origin = text.splitlines()[:1] == ["CHECKED_MODULE " + expected]
    counts = RAN.findall(text)
    failures = sorted(FAILED.findall(text))
    named = sorted(NAMED.findall(text))
    ran = int(counts[0]) if len(counts) == 1 else None
    skipped = len(SKIP.findall(text))
    if record["code"] is None:
        status = "timeout"
    elif not origin or ran is None or not named:
        status = "incomplete"
    elif failures:
        status = "failed"
    elif record["code"] or not re.search(r"^OK(?: .+)?$", text, re.MULTILINE):
        status = "incomplete"
    else:
        status = "passed"
    return {
        "name": name,
        "status": status,
        "origin": origin,
        "ran": ran,
        "skipped_lines": skipped,
        "explicit_passes": len(named),
        "pass_set": data.sha(json.dumps(named).encode()),
        "failures": failures,
        "code": record["code"],
    }


def compare(current, other):
    if current["status"] not in ("passed", "failed") or other["status"] not in ("passed", "failed"):
        return {"status": "incomplete"}
    new = sorted(set(other["failures"]) - set(current["failures"]))
    if new:
        status = "new-failure"
    elif current["status"] == "failed" or other["status"] == "failed":
        status = "baseline-failure"
    elif (
        other["ran"] != current["ran"]
        or current["pass_set"] != other["pass_set"]
        or other["skipped_lines"] != current["skipped_lines"]
    ):
        status = "coverage-change"
    else:
        status = "preserved"
    return {"status": status, "new_failures": new}


def summarize(doc, records):
    summaries = {k: analyze(name, expected, records[k]) for name, k, expected in commands(doc)}
    if set(records) != set(summaries):
        raise ValueError("Unexpected test suite")
    results = {}
    for k, row in summaries.items():
        base = "0" if k.isdecimal() else ("later" if k in ("restored", "later") else "intro")
        results[k] = {"base": base, **compare(summaries[base], row)}
    return {"suites": summaries, "comparisons": results}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    data.options(cli)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    inputs = args.out / "inputs.json"
    spec = json.loads(inputs.read_text())
    data.validate(spec)
    archive = args.out / "tests.json.gz"
    dest = args.out / "tests.json"
    binary = args.out / "build.json"
    meta = {
        "hashes": {
            p.name: data.sha(p.read_bytes())
            for p in (
                inputs,
                binary,
                trial.PROCESS,
                Path(__file__),
                Path(trial.__file__),
                Path(build.__file__),
            )
        }
    }
    if not args.verify:
        if archive.exists() or dest.exists():
            raise FileExistsError("A test archive already exists")
        build.verify(args.cache, spec, json.loads(binary.read_text()))
        items = {}
        for name, k, expected in commands(spec):
            entry = measure(args.cache, name, k)
            items[k] = entry
            print(k, analyze(name, expected, entry), flush=True)
        doc = {"meta": meta, "records": items}
        archive.write_bytes(gzip.compress(json.dumps(doc, sort_keys=True).encode(), mtime=0))
    doc = json.loads(gzip.decompress(archive.read_bytes()))
    if doc["meta"] != meta:
        raise ValueError("Suite or sources changed")
    result = summarize(spec, doc["records"])
    if args.verify:
        if json.loads(dest.read_text()) != result:
            raise ValueError("Different upstream test verdicts")
    else:
        data.save(dest, result)
    print({k: r["status"] for k, r in result["comparisons"].items()})


if __name__ == "__main__":
    main()
