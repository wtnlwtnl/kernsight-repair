"""Audit paired CTest transfers without compiling, loading or executing benchmark sources."""

from __future__ import annotations

import argparse
import gzip
import json
import re
from pathlib import Path
from statistics import median

if __package__:
    from . import ctest_trial as trial
else:
    import ctest_trial as trial


build, worker = trial.build, trial.worker
SHIFT = 5_000_000
HASH = re.compile(r"[a-f0-9]{64}")


def digest(s):
    if not HASH.fullmatch(s):
        raise ValueError("Invalid SHA-256 value")
    return s


def inventory(out):
    records = {}
    stages = {}
    issues = {}
    for path in sorted((out / "preflight").glob("*.json")):
        blob = json.loads(path.read_bytes())
        meta = blob["build"]
        row = blob["record"]
        k = row["key"]
        side = row["side"]
        token = f"{k}-{side}"
        _repo, old, new, label = build.CASES[build.KEYS.index(k)]
        src = {"old": old, "new": new}[side] + ".tar.gz"
        if (
            path.stem.rsplit("-", 1)[0] != token
            or meta["token"] != token
            or not meta["ok"]
            or meta["source"] != src
            or src not in build.META["archives"]
            or len(blob["cpu"]) != 1
            or blob["sources"] != worker.stamp()
            or row["wall_ns"] <= 0
        ):
            raise ValueError("Incorrect CTest source, file or version binding")
        for step in ("configure", "compile"):
            r = meta["steps"][step]
            if r["code"] != 0 or r["params"] != meta["commands"][step] or r["wall_s"] <= 0:
                raise ValueError("Build not complete")
            digest(r["log_sha256"])
        if not blob["executables"]:
            raise ValueError("No executables in build")
        for x in blob["executables"].values():
            digest(x)
        digest(row["output_sha256"])
        if row["ok"]:
            if row["label"] != label:
                raise ValueError("Different named test")
            trial.identity(row)
        else:
            issues[path.name] = row["failure"]
        records[path.name] = blob
        stages[(token, tuple(meta["steps"][q]["log_sha256"] for q in ("configure", "compile")))] = (
            meta
        )
    state = {
        "attempts": len(records),
        "failed": issues,
        "builds": len(stages),
        "build_ms": sum(
            round(step["wall_s"] * 1000) for r in stages.values() for step in r["steps"].values()
        ),
        "preflight_ns": sum(r["record"]["wall_ns"] for r in records.values()),
    }
    return records, state


def verify_header(header, out, key, ready):
    sources = worker.stamp() | {"ctest_trial.py": build.digest(Path(trial.__file__))}
    if (
        header["key"] != key
        or set(header["bindings"]) != set(build.SIDES)
        or header["sources"] != sources
        or len(header["cpu"]) != 1
        or header["flags"] != build.variables()
        or header["time_limit_s"] != 360
        or header["n_ref"] != 16
        or header["n_pairs"] != 13
    ):
        raise ValueError("Change of procedure or host layout")
    digest(header["cmake"])
    commands = []
    for side in build.SIDES:
        sel = header["bindings"][side]
        name = sel["preflight"]
        meta = ready[name]
        row = meta["record"]
        if (
            key != row["key"]
            or side != row["side"]
            or build.digest(out / "preflight" / name) != sel["sha256"]
            or header["identity"] != list(trial.identity(row))
        ):
            raise ValueError("Preflight mismatches trial")
        commands.append(meta["build"]["commands"])
    if commands[0] != commands[1]:
        raise ValueError("Different build options between versions")
    return commands[0]


def read_trial(records, header):
    ids = header["identity"]
    base = []
    pairs = []
    calls = []
    assignments = []
    incomplete = None
    for i in range(29):
        desc = next(records, None)
        if not isinstance(desc, dict) or set(desc) != {"bit", "block", "phase", "order"}:
            raise ValueError("Missing assignment block")
        bit = desc["bit"]
        if i < 16:
            phase, idx = "reference", i
            order = ["new"]
            if bit is not None:
                raise ValueError("Wrong warmup order")
        else:
            phase, idx = "pair", i - 16
            if type(bit) is not int or bit not in (0, 1):
                raise ValueError("Invalid fair assignment")
            assignments.append(bit)
            order = ["new", "old"] if bit else ["old", "new"]
        if desc != {"bit": bit, "block": idx, "phase": phase, "order": order}:
            raise ValueError("Different CTest run sequence")
        block = {}
        for side in order:
            r = next(records, None)
            if not r or r["side"] != side or r["key"] != header["key"] or r["wall_ns"] <= 0:
                raise ValueError("Unmatched invocation")
            calls.append(r["wall_ns"])
            digest(r["output_sha256"])
            if not r["ok"] or list(trial.identity(r)) != ids:
                incomplete = {
                    "phase": phase,
                    "block": idx,
                    "side": side,
                    "reason": r.get("failure", "identity"),
                }
                break
            block[side] = (r["suite_ns"], r["test_ns"])
        if incomplete:
            break
        if phase == "reference":
            base.append(block["new"])
        else:
            pairs.append((bit, block["old"], block["new"]))
    if any(True for _ in records):
        raise ValueError("Additional calls or unreported restart")
    meta = {
        "invocations": len(calls),
        "time_ns": sum(calls),
        "incomplete": incomplete,
        "reference": len(base),
        "pairs": len(pairs),
        "assignments": assignments,
    }
    if not incomplete and (len(calls) != 42 or len(pairs) != 13 or len(base) != 16):
        raise ValueError("Missing CTest data")
    return meta, base, pairs


def twice_reference(base):
    if len(base) != 16 or any(len(z) != 2 or min(z) <= 0 for z in base):
        raise ValueError("Sixteen valid optimized-version clocks required")
    return [sum(sorted(series)[7:9]) for series in zip(*base, strict=True)]


def outcome(ref, old, new, delta=0):
    # Moving each clock in the direction least favorable to this witness.
    fits = 4 * (old[0] + delta) <= 3 * (ref[0] - 2 * delta)
    slow = 4 * (old[1] - delta) > 3 * (ref[1] + 2 * delta)
    no_save = 5 * (new[0] - delta) >= 4 * (old[0] + delta)
    return {
        "fits": fits,
        "slow": slow,
        "masked": fits and slow,
        "without_saving": fits and slow and no_save,
    }


def describe(ref, rows):
    if not rows:
        return {"n": 0}
    detail = []
    for _, old, new in rows:
        a = outcome(ref, old, new)
        b = outcome(ref, old, new, SHIFT)
        if any(b[k] and not a[k] for k in b):
            raise ValueError("Sensitivity direction reversed")
        other = outcome(ref, new, old)
        detail.append(
            {
                **a,
                "robust_masked": b["masked"],
                "robust_without_saving": b["without_saving"],
                "optimized_fits": other["fits"],
                "optimized_slow": other["slow"],
                "optimized_masked": other["masked"],
            }
        )
    clocks = {}
    for j, side in enumerate(build.SIDES, 1):
        clocks[side] = [median(seq) for seq in zip(*(r[j] for r in rows), strict=True)]
    return {
        "n": len(rows),
        "median_ns": clocks,
        **{k: sum(x[k] for x in detail) for k in detail[0]},
    }


def scores(base, pairs):
    ref = twice_reference(base)
    report = {"twice_ns": ref, "overall": describe(ref, pairs)}
    for bit, side in enumerate(build.SIDES):
        report[side + "_first"] = describe(ref, [r for r in pairs if r[0] == bit])
    if report["old_first"]["n"] + report["new_first"]["n"] != report["overall"]["n"]:
        raise ValueError("Missing order stratum")
    return report


def paused_case(ready, key):
    """A prepared comparison is neither a negative result nor an exclusion."""
    entries = {}
    for name, item in ready.items():
        row = item["record"]
        if row["key"] == key and row["ok"]:
            if row["side"] in entries:
                raise ValueError("Ambiguous successful preflights")
            entries[row["side"]] = name
    if set(entries) != set(build.SIDES):
        raise ValueError("A paused case must have two successful preflights")
    before, after = (ready[entries[side]] for side in build.SIDES)
    if (
        trial.identity(before["record"]) != trial.identity(after["record"])
        or before["build"]["commands"] != after["build"]["commands"]
    ):
        raise ValueError("Different preflight suites or flags")
    return {
        "status": "preflight_only",
        "preflights": entries,
        "suite_size": len(before["record"]["roster"]),
        "test": before["record"]["label"],
    }


def study(out, keys, paused=()):
    if len(set(paused)) != len(paused) or not set(paused).issubset(keys):
        raise ValueError("Unknown or duplicate paused comparison")
    ready, setup = inventory(out)
    data = {}
    for key in keys:
        path = out / (key + ".jsonl")
        packed = path.with_suffix(".jsonl.gz")
        if packed.exists():
            if path.exists():
                raise ValueError("Duplicate CTest trial files")
            path = packed
        if key in paused:
            if path.exists():
                raise ValueError("Cannot hide a started comparison")
            data[key] = paused_case(ready, key)
            continue
        if not path.exists():
            # A case may be ineligible only when documented in a failure register.
            reason = json.loads((out / "excluded.json").read_text())[key]
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError("Missing preflight exclusion reason")
            data[key] = {"excluded": reason}
            continue
        with gzip.open(path, "rt") if path == packed else path.open() as f:
            header = json.loads(next(f))
            verify_header(header, out, key, ready)
            entry, base, pairs = read_trial(map(json.loads, f), header)
        entry.update(
            {
                "sha256": build.digest(path),
                "suite_size": len(header["identity"][0]),
                "test": header["identity"][2],
                "method": header["identity"][1],
            }
        )
        if not entry["incomplete"]:
            entry["report"] = scores(base, pairs)
        data[key] = entry
    complete = [r["report"]["overall"] for r in data.values() if "report" in r]
    fields = (
        "masked",
        "without_saving",
        "robust_masked",
        "robust_without_saving",
        "optimized_masked",
    )
    return {
        "cases": data,
        "setup": setup,
        "overall": {
            "selected": len(keys),
            "preflight_only": len(paused),
            "complete": len(complete),
            "calls": sum(x.get("invocations", 0) for x in data.values()),
            "elapsed_ns": sum(x.get("time_ns", 0) for x in data.values()),
            "majorities": {k: sum(x[k] >= 7 for x in complete) for k in fields},
        },
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/ctest"))
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--inspect", nargs="+", choices=build.KEYS)
    cli.add_argument(
        "--paused",
        nargs="+",
        choices=build.KEYS,
        default=(),
        help="Account for ready cases without any formal runs at this checkpoint",
    )
    a = cli.parse_args()
    if a.inspect and a.verify:
        cli.error("Verification requires the full census")
    data = study(a.out, a.inspect or build.KEYS, a.paused)
    dest = a.out / "study.json"
    if a.verify:
        if data != json.loads(dest.read_bytes()):
            raise ValueError("Changed CTest study")
    elif not a.inspect:
        with dest.open("x") as f:
            json.dump(data, f, indent=2, allow_nan=False)
            f.write("\n")
    for key, c in data["cases"].items():
        print(
            key,
            c.get("report", {}).get("overall")
            or c.get("incomplete")
            or c.get("status")
            or c["excluded"],
        )
    print(data["overall"])


if __name__ == "__main__":
    main()
