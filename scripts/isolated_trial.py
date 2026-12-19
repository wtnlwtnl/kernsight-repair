"""Explain the failed Django precheck, without changing a previous decision."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import forms_trial as t

WORKER = Path(__file__).with_name("isolated_worker.py").resolve()
ROLES = ("new", "old", "legacy")
MODULES = ("forms_tests", "model_fields")


def sig():
    h = hashlib.sha256(t.revision().encode())
    for p in (Path(__file__), WORKER):
        h.update(p.read_bytes())
    return h.hexdigest()


def execute(exe, label, package, suite, seed):
    client = t.f.client(label, exe, package, suite, seed)
    client.cmd[-4] = str(WORKER)
    with TemporaryDirectory() as path:
        client.env.update(HOME=path, TMPDIR=path)
        try:
            result = subprocess.run(
                client.cmd,
                cwd=path,
                env=client.env,
                text=True,
                errors="replace",
                timeout=300,
                capture_output=True,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return {"failure": "timeout", "checks": []}
    if result.returncode:
        ids = re.findall(r"^([\w.]+): \(([\w.]+)\)", result.stderr, re.MULTILINE)
        if not ids:
            print(result.stderr[-800:], flush=True)
        return {
            "failure": f"exit:{result.returncode}",
            "checks": sorted([list(pair) for pair in ids]),
        }
    return json.loads(result.stdout)


def collect(args, record, seeds):
    t.f.d.prepare(args.data)
    exe, env = t.f.db.environment(args.env)
    if env != record["source"]["environment"]:
        raise ValueError("Historical environment changed")
    units = {}
    with t.f.work(args.data, t.f.TARGET) as (suite, roots, details):
        if details != record["cases"][-1]["metadata"]:
            raise ValueError("Different edit or source pairing")
        for name in MODULES:
            units[name] = {}
            for role in ROLES:
                runs = [execute(exe, name, roots[role], suite, seed) for seed in seeds]
                print(name, role, [t.check_record(run) for run in runs], flush=True)
                units[name][role] = runs
    return {"signature": sig(), "modules": units, "seeds": seeds}


def timing(record):
    # Mechanism only. The original combined criterion remains binding.
    counts = {}
    cutoff = record["source"]["limit_ns"] * record["source"]["count"]
    for _, _, blocks in record["cases"][-1]["sessions"]:
        for i, ((label, _, order), measurements) in enumerate(blocks):
            if label == "preheat":
                continue
            row = t.sample(i, order, measurements)
            for j, key in enumerate(t.ROLES[1:], 1):
                stats = counts.setdefault(label, {}).setdefault(
                    key,
                    dict.fromkeys(
                        ["both", "relative_only", "absolute_only", "neither", "invalid"], 0
                    ),
                )
                if not row.valid[j]:
                    status = "invalid"
                else:
                    new = row.elapsed[j]
                    ratio = 5 * new < 4 * row.elapsed[0]
                    bound = new <= cutoff
                    status = ("neither", "absolute_only", "relative_only", "both")[
                        int(ratio) * 2 + int(bound)
                    ]
                stats[status] += 1
    return counts


def analyze(doc, record, seeds):
    if doc["signature"] != sig() or doc["seeds"] != seeds or set(doc["modules"]) != set(MODULES):
        raise ValueError("Wrong evidence or test selection")
    focus = record["cases"][-1]
    vars_changed = set(focus["metadata"]["changed"])
    _, before = t.stability(focus["suites"]["new"])
    original = {k for k, v in before.items() if v == "ok"}
    results = {"timing": timing(record)}
    for name, runs in doc["modules"].items():
        if set(runs) != set(ROLES):
            raise ValueError("Missing intervention")
        status = t.protect(runs, vars_changed)
        _, current = t.stability(runs["new"])
        now = {k for k, v in current.items() if v == "ok"}
        then = {k for k in original if k.startswith(name + ".")}
        status["unstable_across_settings"] = sorted(now ^ then)
        for role in runs:
            outcome = status["outcomes"][role]
            reported = [x.get("checks", []) for x in runs[role]]
            outcome["checks"] = reported
            if any(any(len(pair) != 2 or not all(pair) for pair in report) for report in reported):
                raise ValueError("Malformed Django system check report")
        results[name] = status
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--forms", type=Path, default=Path("results/forms"))
    p.add_argument("--django", type=Path, default=Path("results/django"))
    p.add_argument("--out", type=Path, default=Path("runs/isolated"))
    p.add_argument("--env", type=Path, default=Path("runs/django-env"))
    p.add_argument("--data", type=Path, default=Path("data/django"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    original = t.dj.read(args.forms / "forms.json.gz")
    expected = t.analyze(original, t.prerequisites(args.django))
    if expected != json.loads((args.forms / "forms.json").read_text()):
        raise ValueError("Historical Django result does not match")
    if expected[str(t.f.TARGET)]["tests"]["outcomes"]["old"]["by_type"] != {"setup": 1436}:
        raise ValueError("The studied problem is absent")
    seeds = t.schedule()[0]
    table = args.out / "isolated.json.gz"
    results = args.out / "isolated.json"
    if args.verify:
        doc = t.dj.read(table)
        output = analyze(doc, original, seeds)
        if output != json.loads(results.read_text()):
            raise ValueError("Prior evidence changed")
    else:
        if table.exists() or results.exists():
            raise FileExistsError("Use a new output directory")
        doc = collect(args, original, seeds)
        output = analyze(doc, original, seeds)
        args.out.mkdir(exist_ok=True, parents=True)
        t.dj.save(table, doc)
        results.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    for k in MODULES:
        print(k, [(name, item["by_type"]) for name, item in output[k]["outcomes"].items()])
    print(output["timing"]["same"])


if __name__ == "__main__":
    main()
