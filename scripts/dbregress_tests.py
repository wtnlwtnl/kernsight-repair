"""Run the Candidate's changed Tcl scripts on SQLite builds, separately from timing."""

from __future__ import annotations

import argparse
import gzip
import json
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import dbregress_build as native
import dbregress_data as data
import dbregress_trial as trial

SUMMARY = re.compile(r"^(\d+) errors out of (\d+) tests\b", re.MULTILINE)
OK = re.compile(r"^(.+?)\.\.\. Ok\s*$", re.MULTILINE)
FAILED = re.compile(r"^!?Failures on these tests:[ \t]*(.*)$", re.MULTILINE)
TIMEOUT = 240


def classify(result):
    """Only credit observed named passes. SQLite's final accounting check can add one."""
    messages = result["stdout"]
    done = SUMMARY.findall(messages)
    ids = OK.findall(messages)
    failures = [name for row in FAILED.findall(messages) for name in row.split()]
    if result["code"] is None:
        status = "timeout"
    elif len(done) != 1:
        status = "harness"
    elif int(done[0][0]) or failures:
        status = "failed"
    elif result["code"] or not ids:
        status = "unconfirmed"
    else:
        status = "passed"
    return {
        "status": status,
        "named_passes": len(ids),
        "order": data.signature(ids),
        "errors": int(done[0][0]) if len(done) == 1 else None,
        "total": int(done[0][1]) if len(done) == 1 else None,
        "failed": failures,
    }


def assess(candidate, other):
    if candidate["status"] != "passed":
        return "no-comparator"
    if other["status"] == "failed":
        return "new-failure"
    if other["status"] != "passed":
        return other["status"]
    if other != candidate:
        return "coverage-change"
    return "preserved"


# In the 2010 snapshot the Unix make template omits an existing fixture
# source that main.mk includes. Change only the generated Makefile in
# this temporary fixture build. Never touch the timed or upstream C code.
DEMO_TEMPLATE = "f8df54c44071c3ca82db79f99e6f437ad08787c62d94a7131c23647079bdaff0"


def test_inputs(tree, item):
    if (
        item["name"] != "join-order-defaf0d"
        or data.digest((tree / "Makefile.in").read_bytes()) != DEMO_TEMPLATE
    ):
        return []
    source = "src/test_demovfs.c"
    name = b"$(TOP)/src/test_demovfs.c"
    makefile = tree / "Makefile"
    raw = makefile.read_bytes()
    first = b"TESTSRC = \\\n"
    if (
        not (tree / source).is_file()
        or name not in (tree / "main.mk").read_bytes()
        or b"Sqlitetest_demovfs_Init" not in (tree / "src/tclsqlite.c").read_bytes()
        or raw.count(first) != 1
        or name in raw
    ):
        raise ValueError("Unexpected 2010 fixture sources")
    makefile.write_bytes(raw.replace(first, first + b"  " + name + b" \\\n"))
    return [source]


def build(tree, sdk, item):
    config = native.build_steps(item)[0]
    for cmd in (config, ["make", "-j1", "testfixture"]):
        if cmd[0] == "make":
            additions = test_inputs(tree, item)
        try:
            pr = native.build_cmd(tree, sdk, *cmd, timeout=600)
        except subprocess.TimeoutExpired:
            return {"ok": False, "cmd": cmd, "code": None}
        if pr.returncode:
            return {
                "ok": False,
                "cmd": cmd,
                "code": pr.returncode,
                "diagnostic": (pr.stdout[-1300:] + b"\n" + pr.stderr[-2600:]).decode(
                    "utf8", "replace"
                ),
            }
    binary = tree / "testfixture"
    if not binary.is_file() or binary.is_symlink():
        raise ValueError("Invalid testfixture target")
    return {
        "ok": True,
        "binary": data.digest(binary.read_bytes()),
        "extra_fixture_inputs": additions,
        "sqlite3.c": data.digest((tree / "sqlite3.c").read_bytes())
        if (tree / "sqlite3.c").is_file()
        else None,
    }


def execute(tree, test):
    args = [
        *native.isolate(),
        "--ro-bind",
        tree,
        "/build",
        "--chdir",
        "/tmp",
        "--",
        "/build/testfixture",
        "/build/" + test,
    ]
    try:
        pr = subprocess.run(
            args, env=native.variables(), capture_output=True, timeout=TIMEOUT, check=False
        )
        code, stdout, stderr = pr.returncode, pr.stdout, pr.stderr
    except subprocess.TimeoutExpired as e:
        code, stdout, stderr = None, e.stdout or b"", e.stderr or b""
    return {
        "code": code,
        "stdout": stdout.decode("utf8", "replace"),
        "stderr": stderr.decode("utf8", "replace"),
    }


def spec_id(spec, entry, scripts):
    return {
        "case": spec["name"],
        "binding": entry["key"],
        "units": entry["units"],
        "role": entry["role"],
        "digest": data.signature(spec),
        "candidate_tests": scripts,
        "program": data.digest(Path(__file__).read_bytes()),
    }


def fixtures(folder, cache, spec):
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        tree = Path(temp).resolve()
        native.restore(folder, spec, "candidate", tree)
        return {name: (tree / name).read_bytes() for name in spec["tests"]}


def measure(folder, sdk, cache, spec, entry, sources, probe=False):
    expected = spec_id(spec, entry, {k: data.digest(v) for k, v in sources.items()})
    f = cache / "tcl" / spec["name"] / (entry["key"] + ".json")
    if not probe and f.exists():
        row = json.loads(f.read_text())
        if row["input"] != expected:
            raise ValueError("Test cache changed")
        return row
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        tree = Path(temp).resolve()
        native.restore(folder, spec, entry["role"], tree, entry["units"])
        for name, raw in sources.items():
            if entry["role"] == "candidate" and (tree / name).read_bytes() != raw:
                raise ValueError("Changed test source in intervention")
            (tree / name).write_bytes(raw)
        status = build(tree, sdk, spec)
        if probe:
            print(spec["name"], status, flush=True)
            return None
        trials = {}
        if status["ok"]:
            for name, raw in sources.items():
                if (tree / name).read_bytes() != raw:
                    raise ValueError("Changed test source during build")
                trials[name] = execute(tree, name)
        row = {"input": expected, "build": status, "results": trials}
        data.save(f, row)
        print(
            spec["name"], entry["key"], [classify(t)["status"] for t in trials.values()], flush=True
        )
        return row


def digest(spec, build_log, rows):
    cases = {}
    template = {}
    ref = rows["candidate"]["input"]["candidate_tests"]
    if sorted(ref) != sorted(spec["tests"]):
        raise ValueError("Changed list of tests")
    for binding, key in build_log["versions"].items():
        entry = next(r for r in build_log["builds"] if r["key"] == key)
        row = rows[key]
        status = row["build"]
        if row["input"] != spec_id(spec, entry, ref):
            raise ValueError("Unexpected fixture binding")
        if set(row["results"]) != (set(spec["tests"]) if status["ok"] else set()):
            raise ValueError("Unexpected test coverage")
        template[binding] = {
            name: classify(row["results"][name]) if status["ok"] else {"status": "compile"}
            for name in spec["tests"]
        }
        cases[binding] = {
            "compiled": status["ok"],
            "same_amalgamation": status.get("sqlite3.c") == entry["artifacts"]["sqlite3.c"],
            "tests": template[binding],
        }
    for binding, v in cases.items():
        reports = {t: assess(template["candidate"][t], value) for t, value in v["tests"].items()}
        v["comparisons"] = reports
        v["veto"] = "new-failure" in reports.values()
        v["all_preserved"] = set(reports.values()) == {"preserved"}
    return cases


def summarize(roster, raw):
    summaries = {}
    totals = Counter()
    mismatches = Counter()
    for spec, log in roster:
        if not spec["tests"]:
            continue
        name = spec["name"]
        rows = raw[name]
        if set(rows) != set(log["versions"].values()):
            raise ValueError("Missing test fixture")
        summaries[name] = scores = digest(spec, log, rows)
        totals["files"] += len(spec["tests"])
        totals["covered_files"] += sum(
            t["status"] == "passed" for t in scores["candidate"]["tests"].values()
        )
        for v, item in scores.items():
            totals["bindings"] += 1
            totals["compiled"] += item["compiled"]
            totals["executed"] += item["compiled"] * len(spec["tests"])
            if v.isdecimal():
                totals["variants"] += 1
                totals["vetoed"] += item["veto"]
                totals["preserved"] += item["all_preserved"]
                mismatches.update(item["comparisons"].values())
    if set(raw) != set(summaries):
        raise ValueError("Unexpected case in test archive")
    return {"totals": dict(totals), "comparisons": dict(mismatches), "cases": summaries}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    native.options(cli)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--probe", type=int, nargs="+", choices=range(12))
    args = cli.parse_args()
    if not args.verify:
        data.acquire(args.data, args.fetch)
        headers = native.sdk(args.data, args.fetch)
        args.cache.mkdir(parents=True, exist_ok=True)
        if args.probe:
            cases = json.loads((args.out / "sources.json").read_text())
            for i in args.probe:
                entry = {"role": "candidate", "units": [], "key": "candidate"}
                measure(args.data, headers, args.cache, cases[i], entry, {}, probe=True)
            return
    saved = args.out / "tests.json.gz"
    summary = args.out / "tests.json"
    roster = trial.roster(args.out)
    if not args.verify:
        raw = {}
        for spec, log in roster:
            if not spec["tests"]:
                continue
            code = fixtures(args.data, args.cache, spec)
            possible = {r["key"]: r for r in log["builds"] if r["ok"]}
            raw[spec["name"]] = {
                key: measure(args.data, headers, args.cache, spec, possible[key], code)
                for key in log["versions"].values()
            }
        encoded = json.dumps(raw, sort_keys=True, ensure_ascii=True).encode()
        if saved.exists():
            if encoded != gzip.decompress(saved.read_bytes()):
                raise ValueError("Test archive changed")
        else:
            saved.write_bytes(gzip.compress(encoded, mtime=0))
    doc = summarize(roster, json.loads(gzip.decompress(saved.read_bytes())))
    if args.verify:
        if doc != json.loads(summary.read_text()):
            raise ValueError("Changed test analysis")
    else:
        data.save(summary, doc)
    print(doc["totals"], doc["comparisons"])


if __name__ == "__main__":
    main()
