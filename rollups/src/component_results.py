"""Attribute matched removal contrasts to installed tools and target libraries."""

from __future__ import annotations

import argparse
import hashlib
from fractions import Fraction
from itertools import product
from pathlib import Path

from component_files import (
    BASE,
    DROP,
    HERE,
    IDS,
    PAIRS,
    PREFLIGHT,
    described,
    hybrid,
    inventory,
    loads,
)
from records import check
from score import write
from transfer_inputs import schedule, selected
from transfer_results import hex64, read, sample_cost

EFFECTS = ("total", "tools_w", "tools_d", "libs_w", "libs_d", "interaction")


def preflight(path):
    metadata = {}
    for pair in PAIRS:
        row = read(path / "installs" / (pair + ".json"))
        check(row["label"] == pair and row["binaries"] == described(hybrid(pair)), "hybrid identity")
        for field, role in zip(("tools", "libraries"), pair, strict=True):
            target = BASE if role == "w" else DROP
            check(
                row[field] == read(target / "builds" / (IDS[role] + ".json"))["pack"], "wrong archive"
            )
        check(
            len(row["cpu"]) == 1 and row["sha256"] == hashlib.sha256(PREFLIGHT).hexdigest(), "fixture"
        )
        for r, cmd in zip(row["runs"], ("rustc", "rustdoc"), strict=True):
            opts = ["-Zthreads=1", "--edition=2021", "--crate-type=rlib"]
            if cmd == "rustc":
                opts.append("--emit=metadata")
            check(r["name"] == cmd and r["argv"] == opts + ["verify.rs"], "invocation")
            check(
                type(r["status"]) is int
                and type(r["product"]) is bool
                and hex64(r["stderr"])
                and hex64(r["stdout"]),
                "process output",
            )
        check(
            row["accepted"] == all(r["status"] == 0 and r["product"] for r in row["runs"]),
            "compatibility",
        )
        metadata[pair] = row
    return metadata


def effects(ww, dw, wd, dd):
    """First letter denotes tools, second denotes libraries. All units are bp of ww."""
    check(ww > 0 and dd > 0 and all(n is None or n > 0 for n in (dw, wd)), "instruction count")
    values = {"total": ww - dd}
    if dw is not None:
        values.update(tools_w=ww - dw, libs_d=dw - dd)
    if wd is not None:
        values.update(tools_d=wd - dd, libs_w=ww - wd)
    if dw is not None and wd is not None:
        values["interaction"] = ww - dw - wd + dd
    return {k: Fraction(10000 * values[k], ww) for k in EFFECTS if k in values}


def contrasts(costs):
    typical = effects(*(c.mid if c is not None else None for c in costs))
    all_values = [effects(*p) for p in product(*(c if c is not None else (None,) for c in costs))]
    for k in typical:
        yield dict(
            effect=k,
            bp=float(typical[k]),
            low=float(min(r[k] for r in all_values)),
            high=float(max(r[k] for r in all_values)),
            saves=int(typical[k] >= 20),
            always_saves=int(all(r[k] >= 20 for r in all_values)),
            always_small=int(all(abs(r[k]) < 20 for r in all_values)),
            always_lower=int(all(r[k] > 0 for r in all_values)),
        )


def tables(work):
    before = preflight(work)
    menu = selected()
    files = read(BASE / "inputs.json")
    argv, tools = {}, set()
    expected = set()
    rejected = set()
    reports = []
    outcomes = []
    for letter, keys in loads().items():
        group = letter.upper()
        for key in keys:
            commands = {}
            for symbol in ("ww", letter + "w", "w" + letter, letter * 2):
                if symbol[0] == symbol[1]:
                    label = IDS[symbol[0]]
                    folder = BASE if symbol == "ww" else DROP
                    build = read(folder / "builds" / (label + ".json"))
                    position = schedule(label, menu).index(key) + 1
                else:
                    label = symbol
                    build = before[label]
                    if not build["accepted"]:
                        continue
                    folder = work
                    position = keys.index(key) + 1
                    name = f"{label}-{key}.json"
                    failure = work / "failures" / name
                    if failure.is_file():
                        d = read(failure)
                        check(
                            d["label"] == label
                            and d["cell"] == key
                            and d["position"] == position
                            and d["binaries"] == build["binaries"]
                            and d["cpu"] == build["cpu"]
                            and d["kind"] in ("command", "os", "timeout")
                            and hex64(d["error"])
                            and d["source"] == files[menu[key]["benchmark"]],
                            "failed command",
                        )
                        rejected.add(name)
                        continue
                    expected.add(name)
                r = read(folder / "observations" / f"{label}-{key}.json")
                h, c = sample_cost(label, key, position, build, menu[key], r, files, argv, tools)
                if symbol in PAIRS:
                    check(r["cpu"] == build["cpu"], "hybrid CPU")
                reports.append(
                    dict(
                        member=group,
                        cell=key,
                        benchmark=menu[key]["benchmark"],
                        tools=symbol[0],
                        library=symbol[1],
                        version=label,
                        command=h,
                        **c._asdict(),
                    )
                )
                commands[symbol] = c
            ordering = ("ww", letter + "w", "w" + letter, letter * 2)
            for result in contrasts([commands.get(v) for v in ordering]):
                outcomes.append(
                    dict(member=group, cell=key, benchmark=menu[key]["benchmark"], **result)
                )
    check({p.name for p in (work / "failures").glob("*.json")} == rejected, "unexpected failure")
    check(
        {p.name for p in (work / "observations").glob("*.json")} == expected,
        "missing or unexpected measurements",
    )
    check(len(tools) == 1, "different profiler")
    status = [
        dict(
            pair=pair,
            accepted=int(row["accepted"]),
            rustc=row["runs"][0]["status"],
            rustdoc=row["runs"][1]["status"],
            sysroot=row["binaries"]["sysroot"],
        )
        for pair, row in before.items()
    ]
    results = dict(inventory=list(inventory()), compatibility=status, counts=reports)
    if outcomes:
        results["effects"] = outcomes
        summaries = []
        for name in ("B", "C"):
            for what in EFFECTS:
                rows = [r for r in outcomes if r["member"] == name and r["effect"] == what]
                if rows:
                    summaries.append(
                        dict(
                            member=name,
                            effect=what,
                            n=len(rows),
                            names=len({q["benchmark"] for q in rows}),
                            saves=sum(x["saves"] for x in rows),
                            always_saves=sum(x["always_saves"] for x in rows),
                            always_small=sum(x["always_small"] for x in rows),
                            always_lower=sum(x["always_lower"] for x in rows),
                            low=min(x["low"] for x in rows),
                            high=max(x["high"] for x in rows),
                        )
                    )
        results["summary"] = summaries
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--measured", type=Path, default=HERE)
    p.add_argument("--output", type=Path, default=HERE / "results")
    a = p.parse_args()
    result = tables(a.measured)
    for k, rows in result.items():
        write(a.output / (k + ".csv"), rows)
    for r in result.get("summary", result["compatibility"]):
        print(r)
