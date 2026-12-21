"""Compare generated parse and macro behavior on immutable compiler snapshots."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

from measure import details, system, workspace
from rerun import stamp
from trees import digest

from records import check
from syntax_inputs import BUILD, MODES, inputs


def primary(raw):
    spans = []
    for line in raw.splitlines():
        if not line.startswith(b"{"):
            continue
        item = json.loads(line)
        if item.get("level") != "error":
            continue
        for pos in item.get("spans", []):
            if pos["is_primary"]:
                spans.append(
                    [pos["line_start"], pos["column_start"], pos["line_end"], pos["column_end"]]
                )
    return spans


def run(root, work, env, kind, name, source):
    path = work / "probe.rs"
    path.write_bytes(source.encode())
    p = subprocess.run(
        [root / "bin/rustc", *MODES[kind]],
        env=env,
        cwd=work,
        capture_output=True,
        timeout=60,
        stdin=subprocess.DEVNULL,
    )
    crash = p.returncode not in (0, 1) or b"internal compiler error" in p.stderr
    return dict(
        name=name,
        source=digest(source.encode()),
        status=p.returncode,
        crash=int(crash),
        stdout=digest(p.stdout),
        stderr=digest(p.stderr),
        positions=primary(p.stderr) if kind == "macro" else None,
    )


def collect(lab, root, label):
    result = dict(
        label=label,
        binaries=details(root),
        cores=sorted(os.sched_getaffinity(0)),
        arguments=MODES,
        started=stamp(),
    )
    env = system(lab)
    records = []
    for kind, name, source in inputs():
        with workspace(lab / "parser-cases") as work:
            records.append(run(root, work, env, kind, name, source))
    check(details(root) == result["binaries"], "compiler changed")
    result.update(ended=stamp(), cases=records)
    return result


def save(lab, root, output, label):
    output.mkdir(exist_ok=True, parents=True)
    dest = output / (label + ".json")
    check(not dest.exists(), "refusing to overwrite")
    print(stamp(), "syntax", label, flush=True)
    result = collect(lab, root, label)
    tmp = dest.with_suffix(".partial")
    tmp.write_text(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
    tmp.replace(dest)
    print(stamp(), label, "complete", len(result["cases"]), flush=True)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("lab", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("label", choices=BUILD)
    ap.add_argument("--compiler", type=Path)
    args = ap.parse_args()
    lab = args.lab.resolve()
    root = args.compiler.resolve() if args.compiler else lab / "repair-frozen"
    save(lab, root, args.output, args.label)
