"""Relate instruction counts to decoded loops in Rust's byte-symbol interner."""

from __future__ import annotations

import argparse
import gzip
import json
import re
from pathlib import Path
from statistics import median

from blob_inputs import HERE, ROLES, UNIT, original
from blob_results import funcs
from merge_blob import CI, SOURCE, earlier
from merge_blob import ROLES as MATCHES
from records import ROOT, check, rows
from score import write

PROCEDURE = "<rustc_span::symbol::ByteSymbol>::intern"
STRING = "<rustc_span::symbol::Interner>::intern_str"
RESIZE = "<hashbrown::raw::RawTable<(&[u8], u32)>>::reserve_rehash::<<rustc_span::symbol::Interner>::intern_inner::{closure#0}::{closure#1}>"
BITS = {"p": "0000", "w": "1111"}


def pairs():
    for k in ROLES:
        yield 163111, "ci", k
    for method, roles in MATCHES.items():
        for k in roles:
            yield 166613, method, k


def locate(n, method, k, bridge=CI, source=SOURCE):
    if n == 163111:
        check(method == "ci", "CI only")
        ref = original(k)
    else:
        check(n == 166613, "sample")
        ref = earlier(method, k, bridge, source)[1]
    if method == "build":
        record = json.loads((source / "builds" / (BITS[k] + ".json")).read_bytes())
        return dict(
            artifact=record["pack"], driver=record["binaries"]["driver"], url="", size=record["bytes"]
        )
    archive = ref["archives"]["rustc"]
    url = (
        "https://ci-artifacts.rust-lang.org/rustc-builds/"
        + ref["sha"]
        + "/rustc-nightly-x86_64-unknown-linux-gnu.tar.xz"
    )
    check(re.fullmatch("[a-f0-9]{40}", ref["sha"]) and archive["url"] == url, "unexpected CI source")
    return dict(artifact=archive["sha256"], driver="", url=url, size=archive["bytes"])


def verify_code(code, size):
    check(code and code[0]["pc"] == 0, "missing entry")
    prev = -1
    for r in code:
        check(prev < r["pc"] < size and re.fullmatch("[a-z][a-z0-9.]*", r["op"]), "instruction")
        check(type(r["step"]) is int and type(r["reads"]) is int and r["reads"] >= 0, "operands")
        check(r["to"] is None or type(r["to"]) is int and r["op"].startswith("j"), "target")
        prev = r["pc"]


def loops(code):
    """Report every direct backward branch within the symbol, including non-candidates."""
    index = {v["pc"]: i for i, v in enumerate(code)}
    for i, r in enumerate(code):
        target = r["to"]
        if target not in index or target >= r["pc"]:
            continue
        block = code[index[target] : i + 1]
        linear = not any(x["op"].startswith(("j", "call", "ret", "loop")) for x in block[:-1])
        conditional = r["op"] not in ("jmp", "jmpq")
        steps = [v["step"] for v in block if v["step"]]
        stride = steps.count(16)
        loads = sum(v["reads"] for v in block)
        yield dict(
            start=target,
            last=r["pc"],
            static=len(block),
            linear=int(linear),
            conditional=int(conditional),
            adds_16=stride,
            reads_64=loads,
            candidate=int(linear and conditional and stride == 1),
            body=" ".join(v["op"] for v in block),
        )


def select(record):
    bodies = []
    for j, fun in enumerate(record["functions"]):
        check("ByteSymbol" in fun["name"] and "intern" in fun["name"], "function")
        verify_code(fun["code"], fun["bytes"])
        bodies.extend(dict(function=j, **row) for row in loops(fun["code"]))
    options = [r for r in bodies if r["candidate"]]
    chosen = options[0] if len(options) == len(record["functions"]) == 1 else None
    return bodies, chosen


def attribution(trace, name):
    counts = []
    for j, r in enumerate(trace["runs"]):
        if r["name"] == name:
            raw = funcs(trace["counts"], j)
            check(sum(raw.values()) == r["instructions"], "profile total")
            if PROCEDURE in raw:
                counts.append(raw[PROCEDURE])
    check(len(counts) in (0, 3), "inconsistent function labels")
    return counts


def changes(labels, n, trace, chosen):
    start = 15 if n == 163111 else 0
    for t in (0, 15, 30) if n == 163111 else (0, 30):
        a = attribution(trace, f"b{start}-t{t}")
        b = attribution(trace, f"b30-t{t}")
        ready = bool(a and b)
        lo = min(b) - max(a) if ready else ""
        hi = max(b) - min(a) if ready else ""
        center = median(b) - median(a) if ready else ""
        steps = (30 - start) * UNIT // 16
        available = chosen is not None and ready
        prediction = chosen["static"] * steps if chosen is not None else ""
        yield dict(
            **labels,
            start_mib=start,
            end_mib=30,
            text_mib=t,
            blocks=steps,
            count_before=median(a) if a else "",
            count_after=median(b) if b else "",
            actual=center,
            low=lo,
            high=hi,
            prediction=prediction,
            error=center - prediction if available else "",
            low_error=lo - prediction if available else "",
            high_error=hi - prediction if available else "",
        )


def source_differences(path, bridge):
    records = list(rows(path))
    by = {(int(r["event"]), r["role"]): r for r in records}
    wanted = {(n, k) for n, m, k in pairs() if m == "ci"}
    check(set(by) == wanted and len(records) == len(wanted), "source coverage")
    for (n, r), d in by.items():
        rev = locate(n, "ci", r, bridge)["url"].split("/")[-2]
        check(d["revision"] == rev, "source revision")
        for name in ("source", "lock", "intern", "bytes", "text", "inner"):
            check(re.fullmatch("[0-9a-f]{64}", d[name]), "source hash")
        for name in ("intern", "bytes", "text", "inner"):
            check(1 <= int(d[name + "_first"]) < int(d[name + "_last"]), "lines")
    for n, k in sorted(wanted):
        d = by[n, k]
        prev = by[n, "p"]
        yield dict(
            event=n,
            role=k,
            revision=d["revision"],
            **{
                field + "_same": int(d[field] == prev[field])
                for field in ("source", "lock", "packages", "intern", "bytes", "text", "inner")
            },
        )


def functions(trace):
    """Three observations per setting, with their own labels and the median-total repeat."""
    data = {}
    for j, r in enumerate(trace["runs"]):
        names = funcs(trace["counts"], j)
        check(sum(names.values()) == r["instructions"], "totals")
        grouped = dict(
            total=r["instructions"],
            byte=names[PROCEDURE] if PROCEDURE in names else None,
            text=names[STRING] if STRING in names else None,
            resize=names[RESIZE] if RESIZE in names else None,
        )
        data.setdefault(r["name"], []).append(grouped)
    for samples in data.values():
        check(len(samples) == 3, "triplicate")
        samples.sort(key=lambda row: row["total"])
    return data


def contributions(event, method, batch):
    parent = batch["p"]
    for k, d in batch.items():
        if k == "p":
            continue
        check(parent.keys() == d.keys(), "input set")
        for name in sorted(d):
            before, after = parent[name], d[name]
            out = dict(event=event, method=method, role=k, setting=name)
            # An absent profiler label is different from an observed zero count.
            for tag in ("total", "byte", "resize", "text"):
                exists = all(r[tag] is not None for r in before + after)
                delta = [x[tag] - y[tag] for x in after for y in before] if exists else []
                out[tag] = after[1][tag] - before[1][tag] if exists else ""
                out[tag + "_min"] = min(delta) if delta else ""
                out[tag + "_max"] = max(delta) if delta else ""
            if out["byte"] != "" and out["resize"] != "":
                out["rest"] = out["total"] - out["byte"] - out["resize"]
            else:
                out["rest"] = ""
            yield out


def slopes(table, estimates):
    for r in table:
        group = [
            x
            for x in estimates
            if (x["event"], x["method"], x["role"]) == (r["event"], r["method"], r["role"])
        ]
        check(len(group) == (3 if r["event"] == 163111 else 2), "slope coverage")
        measured = [x for x in group if x["error"] != ""]
        yield dict(
            event=r["event"],
            method=r["method"],
            role=r["role"],
            body=r["body"],
            comparisons=len(group),
            available=len(measured),
            exact=sum(x["error"] == 0 for x in measured),
            all_exact=sum(x["low_error"] == x["high_error"] == 0 for x in measured),
            largest_error=max((abs(x["error"]) for x in measured), default=""),
            max_over_pairs=max(
                (max(abs(x["low_error"]), abs(x["high_error"])) for x in measured), default=""
            ),
        )


def decomposed(batch):
    for row in batch:
        if row["setting"] != "b30-t30":
            continue
        key = row["event"], row["method"], row["role"]
        [ref] = [
            x
            for x in batch
            if (x["event"], x["method"], x["role"]) == key and x["setting"] == "b0-t0"
        ]
        out = dict(event=row["event"], method=row["method"], role=row["role"])
        for label in ("total", "byte", "resize", "rest", "text"):
            value = row[label]
            previous = ref[label]
            out[label] = value
            out[label + "_excess"] = value - previous if value != "" and previous != "" else ""
        # Do not substitute a zero for an unresolved function. Only subtract
        # label contrasts that are present on both sides at both lengths.
        fields = [k + "_excess" for k in ("byte", "resize", "text") if out[k + "_excess"] != ""]
        out["attributed"] = len(fields)
        out["remainder"] = out["total_excess"] - sum(out[k] for k in fields)
        if all(out[k + "_excess"] != "" for k in ("byte", "resize", "rest")):
            check(
                out["total_excess"] == out["byte_excess"] + out["resize_excess"] + out["rest_excess"],
                "residual",
            )
        yield out


def report(directory, first, later, bridge=CI, source=SOURCE):
    table, raw, estimates = [], [], []
    batches = {}
    paths = set()
    for n, m, k in pairs():
        labels = dict(event=n, method=m, role=k)
        file = directory / f"{n}-{m}-{k}.json"
        paths.add(file.name)
        d = json.loads(file.read_bytes())
        expected = locate(n, m, k, bridge, source)
        check(all(d[j] == x for j, x in labels.items()) and d["source"] == expected, "build")
        check(
            re.fullmatch(r"[a-f0-9]{64}", d["driver"])
            and (not expected["driver"] or expected["driver"] == d["driver"]),
            "driver",
        )
        bodies, chosen = select(d)
        raw.extend(dict(**labels, **row) for row in bodies)
        table.append(
            dict(
                **labels,
                functions=len(d["functions"]),
                branches=len(bodies),
                candidates=sum(x["candidate"] for x in bodies),
                body=chosen["static"] if chosen else "",
                driver=d["driver"],
            )
        )
        name = first / (k + ".json.gz") if n == 163111 else later / (m + "-" + k + ".json.gz")
        trace = json.loads(gzip.decompress(name.read_bytes()))
        check(trace["role"] == k and trace.get("method", "ci") == m, "measurement")
        if m == "ci":
            check(trace["archives"]["rustc"]["sha256"] == expected["artifact"], "profile archive")
        else:
            check(trace["binaries"]["driver"] == d["driver"], "profile driver")
        batches.setdefault((n, m), {})[k] = functions(trace)
        estimates.extend(changes(labels, n, trace, chosen))
    check(paths == {p.name for p in directory.glob("*.json")}, "unexpected records")
    costs = [x for (n, m), d in batches.items() for x in contributions(n, m, d)]
    return dict(
        loop_builds=table,
        loop_summary=list(slopes(table, estimates)),
        loop_full=list(decomposed(costs)),
        loop_branches=raw,
        loop_slopes=estimates,
        loop_sources=list(source_differences(HERE / "sources.csv", bridge)),
        loop_costs=costs,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name, folder in [
        ("records", HERE / "loops"),
        ("first", HERE / "observations"),
        ("later", HERE / "merge"),
        ("bridge", CI),
        ("source", SOURCE),
        ("output", ROOT / "replication/results"),
    ]:
        p.add_argument("--" + name, type=Path, default=folder)
    args = p.parse_args()
    data = report(args.records, args.first, args.later, args.bridge, args.source)
    for name, table in data.items():
        write(args.output / (name + ".csv"), table)
    print("builds", len(data["loop_builds"]), "comparisons", len(data["loop_slopes"]))
