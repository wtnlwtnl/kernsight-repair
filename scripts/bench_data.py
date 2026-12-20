"""Recover only public timing vectors and provenance from the TOSEM short benchmark artifact.

Read as bytes, never extract paths or execute anything. Analysis excludes
identifiers in command lines and preserves their digests for auditing.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import tarfile
from collections import Counter
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

from package_data import obtain

REPO = "sstanoje/reproducible-short-running-benchmarking"
REF = "7013b966aa89b37be7069d4c59d7166b23f31973"
URL = f"https://codeload.github.com/{REPO}/tar.gz/{REF}"
SHA256 = "05d16caba644db9da90db6727b894438103475050b05858b222a059e620423b3"
SUITES = {"dacapo": 6, "dacapo_con_scala": 9, "parsec": 8, "polyBenchC": 30, "renaissance": 13}
ENVS = ("laptop", "idle_UMA_server", "busy_UMA_server", "idle_NUMA_server", "busy_NUMA_server")
FAMILIES = {
    "PH": ("base", "pinning", "hyper_threading", "pinned_hyper_threading"),
    "TG": ("base", "turbo_boost", "scaling_governors", "turbo_boost_scaling_governors"),
}
OPTIONS = sorted(set().union(*FAMILIES.values()))
NAME = "times.jsonl.gz"
COUNT = 105
DROP = 5
DECIMAL = r"([0-9]+(?:\.[0-9]+)?)"
BENCH = re.compile(DECIMAL + r"\s+msec\b")
REN = re.compile(r"completed \(" + DECIMAL + r"\s+ms\)")


def duration(value, units=1_000_000):
    if (
        not isinstance(value, str)
        or not re.fullmatch(DECIMAL, value)
        or units not in (10**6, 10**9)
    ):
        raise ValueError("Expected milliseconds from an archived timing")
    ticks = (Decimal(value) * units).to_integral_value(rounding=ROUND_HALF_EVEN)
    if ticks <= 0 or ticks > 2**50:
        raise ValueError(f"Unexpected duration in ms: {value!r}")
    return int(ticks)


def durations(data, suite, name):
    values = []
    excluded = 0
    for line in data.decode().splitlines():
        if "msec" in line:
            if "processed " in line and "requests per second" in line:
                excluded += 1
                continue
            if suite in ("dacapo", "dacapo_con_scala") and not (
                "completed warmup " in line or "PASSED" in line
            ):
                raise ValueError("Unrecognized DaCapo completion line")
            match = BENCH.search(line)
        elif "completed (" in line and " ms)" in line:
            match = REN.search(line)
        else:
            continue
        if not match:
            raise ValueError("Wrong number or units")
        duration(match.group(1))
        values.append(match.group(1))
    if len(values) != COUNT or excluded != (
        COUNT if (suite, name) == ("dacapo", "lusearch") else 0
    ):
        raise ValueError(f"Unexpected repetition counts {suite}/{name}: {len(values)}/{excluded}")
    return values[DROP:]


def flags(data, env, variant):
    governors = {v for k, v in data.items() if k.startswith("Scaling governor ")}
    if len(governors) != 1:
        raise ValueError("Nonuniform governor")
    setting = {
        "turbo": data["Turboboost"],
        "smt": data["Hyper threading"],
        "isolated": data["Isolated cpus"],
        "cstate": data["Max C state"],
        "governor": next(iter(governors)),
        "load": data.get("Stress"),
    }
    if (
        setting["load"]
        != (None if env == "laptop" else "stress" if env.startswith("busy") else "no stress")
        or setting["cstate"] != "9"
        or bool(setting["isolated"]) != (variant in FAMILIES["PH"][1::2])
        or setting["smt"] != ("disabled" if variant in FAMILIES["PH"][2:] else "enabled")
        or setting["governor"]
        != (
            "performance"
            if variant in FAMILIES["TG"][2:]
            else "schedutil"
            if "NUMA" in env
            else "powersave"
        )
        or setting["turbo"] != ("disabled" if variant in FAMILIES["TG"][1::2] else "enabled")
    ):
        raise ValueError(f"Unexpected recorded settings for {env} {variant}")
    return setting


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def recover(archive):
    groups = {}
    files = set()
    prefix = REPO.split("/")[-1] + "-" + REF + "/"
    with tarfile.open(archive, "r|gz") as t:
        for f in t:
            if not f.isfile() or not f.name.startswith(prefix):
                continue
            key = f.name[len(prefix) :]
            parts = key.split("/")
            if (
                len(parts) != 7
                or parts[0] != "results"
                or parts[3] != "default_configuration_results"
            ):
                continue
            _, suite, env, _, opt, folder, filename = parts
            if opt not in OPTIONS or not (filename.endswith(".txt") or filename == "config.json"):
                continue
            if suite not in SUITES or env not in ENVS or key in files or f.size > 32_000_000:
                raise ValueError(f"Unexpected input {key}")
            files.add(key)
            content = t.extractfile(f).read()
            group = groups.setdefault(
                (env, suite, opt),
                {"env": env, "suite": suite, "variant": opt, "folder": folder, "programs": {}},
            )
            if group["folder"] != folder:
                raise ValueError("Multiple folders for one experiment")
            digest = checksum(content)
            if filename == "config.json":
                group["flags"] = flags(json.loads(content), env, opt)
                group["config"] = digest
            elif filename == "commands.txt":
                group["commands"] = digest
                lines = [x for x in content.splitlines() if x.strip()]
                group["command_lines"] = len(lines)
                group["taskset"] = sum(b"taskset " in x for x in lines)
            else:
                name = filename[:-4]
                try:
                    ms = durations(content, suite, name)
                except ValueError as e:
                    raise ValueError(key) from e
                group["programs"][name] = {"hash": digest, "ms": ms}
    return [groups[k] for k in sorted(groups)]


def verify(data, units=10**6):
    result = {}
    names = {}
    for item in data:
        key = item["env"], item["suite"], item["variant"]
        env, suite, variant = key
        if key in result or suite not in SUITES or env not in ENVS or variant not in OPTIONS:
            raise ValueError(f"Unexpected benchmark group {key}")
        # Ten Scala/UMA directories contain all measurements and the
        # configuration, but no commands.txt. Never infer absent runners.
        missing = (
            suite == "dacapo_con_scala"
            and "_UMA_" in env
            and variant
            in {"base", "pinning", "hyper_threading", "turbo_boost", "scaling_governors"}
        )
        if not item["folder"] or missing != ("commands" not in item):
            raise ValueError("Changed command manifest")
        if missing:
            if "command_lines" in item or "taskset" in item:
                raise ValueError("Unexpected command statistics")
        elif item["command_lines"] <= 0 or item["taskset"] not in range(item["command_lines"] + 1):
            raise ValueError("Missing command information")
        f = item["flags"]
        flags(
            {
                "Turboboost": f["turbo"],
                "Scaling governor 0": f["governor"],
                "Hyper threading": f["smt"],
                "Isolated cpus": f["isolated"],
                "Max C state": f["cstate"],
                "Stress": f["load"],
            },
            env,
            variant,
        )
        programs = item["programs"]
        if len(programs) != SUITES[suite] or set(programs) != names.setdefault(
            suite, set(programs)
        ):
            raise ValueError(f"Changed benchmark list {key}")
        if any(
            not re.fullmatch("[0-9a-f]{64}", s)
            for s in [
                *(() if missing else (item["commands"],)),
                item["config"],
                *(v["hash"] for v in programs.values()),
            ]
        ):
            raise ValueError("Missing file hashes")
        if any(len(v["ms"]) != COUNT - DROP for v in programs.values()):
            raise ValueError("Missing duration")
        result[key] = {k: [duration(t, units) for t in v["ms"]] for k, v in programs.items()}
        if any(sum(values) > 2**51 for values in zip(*result[key].values(), strict=True)):
            raise ValueError("Times too large to represent limits exactly")
    if len(result) != len(ENVS) * len(SUITES) * len(OPTIONS):
        raise ValueError("Incomplete configuration set")
    return result


def read(out):
    with gzip.open(out / NAME, "rt") as inp:
        return [json.loads(s) for s in inp]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, default=Path("data/bench") / (REF + ".tar.gz"))
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--out", type=Path, default=Path("runs/bench"))
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--verify-source", action="store_true")
    modes.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if args.verify:
        records = read(args.out)
    else:
        obtain(args.archive, URL, SHA256, args.fetch)
        records = recover(args.archive)
    verify(records)
    if args.verify_source:
        if read(args.out) != records:
            raise ValueError("Archive reconstruction differs")
    elif not args.verify:
        args.out.mkdir(exist_ok=True, parents=True)
        with gzip.open(args.out / NAME, "xt", compresslevel=9) as out:
            for row in records:
                out.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
    print(len(records), "groups", sum(len(r["programs"]) for r in records), "timing vectors")
    print(
        Counter(
            "unavailable"
            if "commands" not in r
            else (
                bool(r["flags"]["isolated"]),
                r["taskset"] == r["command_lines"],
                r["taskset"] > 0,
            )
            for r in records
        )
    )


if __name__ == "__main__":
    main()
