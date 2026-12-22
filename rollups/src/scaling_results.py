"""Verified paired instruction savings and differences for the later-revision symbol test."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from fusion_cases import FIELDS as COUNTERS
from fusion_results import counter_check
from records import check
from scaling_inputs import (
    ANSWER,
    BINARY,
    FIELDS,
    FILES,
    HERE,
    LABELS,
    LIBRARY,
    LOCK,
    SIZES,
    TARGET,
    VGCMD,
    consumer,
    fingerprint,
    sequence,
    sha,
    study,
)
from score import write
from transfer_results import hex64


class Interval(NamedTuple):
    low: int
    mid: int
    high: int

    def __sub__(self, rhs):
        return Interval(self.low - rhs.high, self.mid - rhs.mid, self.high - rhs.low)


def triplet(v):
    check(len(v) == 3 and all(type(x) is int and x > 0 for x in v), "triplicate instructions")
    return Interval(*sorted(v))


def load(p):
    return json.loads(p.read_bytes())


def verify_lock():
    plan = load(LOCK)
    check(plan["fixed"] == study() and set(plan["variants"]) == set(LABELS), "source plan")
    for q in plan["variants"].values():
        check(
            hex64(q["tree"])
            and set(q["files"]) == set(FILES)
            and all(map(hex64, q["files"].values())),
            "tracked files",
        )
    check(len({q["tree"] for q in plan["variants"].values()}) == 3, "source trees")
    return plan


def versions(folder):
    return installed(folder, verify_lock(), LABELS)


def installed(folder, plan, labels):
    """Check installed target files, compiler identities and build environment."""
    check(labels[0] == "base", "require unedited compiler first")
    output = []
    tools = {}
    base = {}
    reports = set()
    for name in labels:
        record = load(folder / (name + ".json"))
        check(
            record["version"] == name and record["source"] == plan["variants"][name],
            "different source",
        )
        files = record["files"]
        refs = {k: h for k, h in files.items() if k.startswith("lib/rustlib/" + TARGET + "/lib/")}
        driver = [f for f in files if f.startswith("lib/librustc_driver") and f.endswith(".so")]
        check(
            len(refs) > 0
            and len(driver) == 1
            and len(files) == len(refs) + 2
            and all(map(hex64, files.values())),
            "snapshot files",
        )
        expected = dict(rustc=files["bin/rustc"], driver=files[driver[0]], sysroot=fingerprint(files))
        check(expected == record["binaries"], "installation changed")
        check(
            record["cpus"]
            and len(record["cpus"]) == len(set(record["cpus"]))
            and record["started"] <= record["ended"],
            "build",
        )
        check(
            TARGET in record["rustc"] and record["valgrind"].startswith("valgrind-"), "tool reports"
        )
        reports.add((record["rustc"], record["valgrind"], tuple(record["cpus"])))
        tools[name] = expected
        if name == "base":
            base = refs
        output.append(
            dict(
                version=name,
                tree=record["source"]["tree"],
                **expected,
                target_files=len(refs),
                target_hash=fingerprint(refs),
                changed_from_base=sum(refs.get(k) != base.get(k) for k in refs.keys() | base.keys()),
            )
        )
    check(
        len({k["driver"] for k in output}) == len(labels) and len(reports) == 1,
        "compiler or profiler changed",
    )
    return output, tools


def score_cell(source, cmd, order, record, tools):
    cell = source["id"]
    check(record["cell"] == source and record["mode"] == cmd, "wrong setting")
    check(record["builds"] == tools and type(record["cpu"]) is int and record["cpu"] >= 0, "tools")
    check(
        record["library"] == LIBRARY
        and record["argv"] == consumer(cmd)
        and record["collector"] == VGCMD,
        "invocation",
    )
    check(hex64(record["rlib"]) and record["main"] == sha(BINARY), "consumer")
    runs = record["runs"]
    check([x["version"] for x in runs] == ["checked", *order], "execution order")
    data = {k: [] for k in FIELDS}
    calls = []
    errors = 0
    trace = None
    for i, r in enumerate(runs):
        name = r["version"]
        check(r["status"] == "timeout" or type(r["status"]) is int, "invalid exit")
        check(hex64(r["stderr"]), "stderr")
        if r["status"] != "timeout":
            check(r["started"] <= r["ended"] and hex64(r["stdout"]), "timing or output")
        ok = r["status"] == 0
        if ok:
            check(r["bytes"] > 0 and hex64(r["product"]), "missing object or binary")
            check(
                ("execution" in r) == (cmd == "link") and ("accepted" in r) == (cmd == "link"),
                "executed object",
            )
            if cmd == "link":
                good = r["execution"] == dict(status=0, stdout=sha(ANSWER), stderr=sha(b""))
                check(good == r["accepted"], "application result")
                ok = ok and good
            if name == "checked":
                check("instructions" not in r and isinstance(r["rows"], list), "checker measured")
                check(len(r["rows"]) <= 1 and (cmd == "obj" or r["rows"]), "collector access")
                for row in r["rows"]:
                    check(set(row) == {"crate", "lto", *COUNTERS}, "counter schema")
                    check(row["crate"] == "Executable" and row["lto"] == "No", "unexpected setup")
                    counter_check(row)
                    trace = {k: row[k] for k in COUNTERS}
            else:
                check(
                    "rows" not in r and type(r["instructions"]) is int and r["instructions"] > 0,
                    "unexpected counters",
                )
                data[name].append(r["instructions"])
        else:
            check("rows" not in r and "instructions" not in r, "counters from failed invocation")
        errors += int(not ok)
        calls.append(
            dict(
                cell=cell,
                mode=cmd,
                position=i,
                label=name,
                cpu=record["cpu"],
                status=r["status"],
                ok=int(ok),
                instructions=r.get("instructions", ""),
                product=r.get("product", ""),
            )
        )
    row = dict(
        cell=cell,
        family=source["family"],
        amount=source["amount"],
        mode=cmd,
        cpu=record["cpu"],
        first=order[0],
        rlib=record["rlib"],
        failures=errors,
        distinct_outputs=len({r["product"] for r in calls if r["ok"]}),
        compared=int(trace is not None),
        **(trace if trace is not None else dict.fromkeys(COUNTERS, "")),
    )
    saving = None
    if not errors:
        a, b = (triplet(data[k]) for k in FIELDS)
        saving = a - b
        row.update(
            baseline=a.mid,
            edited=b.mid,
            saved=saving.mid,
            low=saving.low,
            high=saving.high,
            pct=100 * saving.mid / a.mid,
        )
    else:
        row.update(dict.fromkeys(("baseline", "edited", "saved", "low", "high", "pct"), ""))
    return calls, row, saving


def compare(bucket):
    """Every term represents a different measured cell of the factorial design."""
    for n in SIZES[1:]:
        for comparison, control in (
            ("named vs empty", ("empty", 0)),
            ("ordinary vs empty", ("empty", 0)),
            ("named vs ordinary", ("ordinary", n)),
        ):
            arm = comparison.split()[0], n
            gap = {}
            for mode in ("link", "obj"):
                target = bucket[(*arm, mode)]
                base = bucket[(*control, mode)]
                if target is not None and base is not None:
                    gap[mode] = target - base
            if len(gap) == 2:
                gap["link minus obj"] = gap["link"] - gap["obj"]
            for mode in ("link", "obj", "link minus obj"):
                d = gap.get(mode)
                yield dict(
                    n=n,
                    contrast=comparison,
                    mode=mode,
                    available=int(d is not None),
                    **(d._asdict() if d is not None else dict.fromkeys(Interval._fields, "")),
                )


def tables(path):
    builds, tools = versions(path / "builds")
    expected = set()
    calls = []
    rows = []
    bucket = {}
    libs = {}
    assignment = {}
    for cell, cmd, order in sequence():
        filename = "obs-" + cell["id"] + "-" + cmd + ".json"
        expected.add(filename)
        records, row, shift = score_cell(
            cell, cmd, order, load(path / "observations" / filename), tools
        )
        check(
            assignment.setdefault(cell["slot"], row["cpu"]) == row["cpu"],
            "different core within slot",
        )
        check(libs.setdefault(cell["id"], row["rlib"]) == row["rlib"], "different artifact")
        calls.extend(records)
        rows.append(row)
        bucket[cell["family"], cell["amount"], cmd] = shift
    check(
        {p.name for p in (path / "observations").glob("*.json")} == expected, "unexpected observation"
    )
    check(len(libs) == len(set(libs.values())), "reused dependency")
    return dict(
        scaling_builds=builds,
        scaling_calls=calls,
        scaling_cells=rows,
        scaling_contrasts=list(compare(bucket)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--measured", type=Path, default=HERE)
    p.add_argument("--output", type=Path, default=HERE / "results")
    a = p.parse_args()
    result = tables(a.measured)
    for name, data in result.items():
        write(a.output / (name + ".csv"), data)
    print(
        "Calls by compiler and success",
        Counter((r["label"], r["ok"]) for r in result["scaling_calls"]),
    )
    for row in result["scaling_contrasts"]:
        if row["n"] == SIZES[-1]:
            print(row)
