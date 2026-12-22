"""Trace numerical article inputs to the actual source rows and places of use."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from pathlib import Path

import experiment_values
import paper_values
from records import ROOT, check

TEX = ROOT / "manuscript"
DESCRIPTION = {
    "scalar": "integer",
    "sep": "grouped integer",
    "f2": "round to 2 decimals",
    "percent": "× 100, 2 decimals",
    "tenth": "× 100, 1 decimal",
    "bp3": "bp ÷ 100, signed, 3 decimals",
    "bp4": "bp ÷ 100, signed, 4 decimals",
    "bp4_unsigned": "bp ÷ 100, 4 decimals",
    "megabytes": "bytes ÷ 1,000,000, 2 decimals",
    "from_bp": "bp ÷ 100, 3 decimals",
    "bp_saved": "invert a negative bp change and divide by 100, 3 decimals",
    "grouped_integer": "grouped integer",
    "increase_count": "negate a negative saving, grouped integer",
    "saving": "report magnitude of a decrease, 3 decimals",
    "rise": "report magnitude of an increase, 3 decimals",
    "magnitude": "report magnitude, 3 decimals",
    "three_places": "round to 3 decimals",
}
SECTIONS = {
    "main": "Abstract",
    "opening": "Introduction",
    "method": "Design",
    "coverage": "RQ1",
    "robustness": "RQ2",
    "replay": "RQ3",
    "intervention": "RQ4",
    "rebuilding": "RQ5",
    "repair": "RQ5",
    "discussion": "Discussion",
    "appendix": "Appendix",
    "validity": "Appendix",
    "ordering": "Appendix",
    "certificates": "Appendix",
    "mechanisms": "Appendix",
    "projections": "Appendix",
    "implementation": "Appendix",
    "quartetchecks": "Appendix",
}
FEATURED = (
    "rollups",
    "flagged",
    "complete",
    "gain",
    "best",
    "union",
    "points",
    "sign.reads",
    "sign.minimum",
    "read.capacity",
    "case.total",
    "target.keys",
    "other.keys",
    "target.reduced",
    "other.reduced",
    "edit.peek.saving",
    "edit.both.unused",
)


def aggregates():
    rows = paper_values.table("results/cohort")
    pos = sum(int(row["d"]) > 0 for row in rows)
    full = sum(int(row["complete"]) for row in rows)
    return {
        "rollups": ("number of rows", len(rows), "scalar"),
        "roster": ("sum of n", sum(int(x["n"]) for x in rows), "sep"),
        "flagged": ("rows with d > 0", pos, "scalar"),
        "incomplete": (
            "rows with d > 0 and complete = 0",
            sum(int(x["d"]) > 0 and not int(x["complete"]) for x in rows),
            "scalar",
        ),
        "flaggedShare": ("rows with d > 0 / all rows", pos / len(rows), "tenth"),
    }, full


def locations(root=TEX):
    uses = defaultdict(list)
    stages = (root / "main.tex").read_text("utf8")
    files = [
        n
        for n in re.findall(r"\\input\{([a-zA-Z0-9_-]+)\}", stages)
        if n not in ("numbers", "experiments")
    ]
    for filename in ("main", *files):
        for i, line in enumerate((root / (filename + ".tex")).read_text("utf8").splitlines(), 1):
            line = re.split(r"(?<!\\)%", line)[0]
            for value in dict.fromkeys(re.findall(r"\\rv\{([a-zA-Z0-9.-]+)\}", line)):
                check(filename in SECTIONS, "section not assigned for " + filename)
                uses[value].append((SECTIONS[filename], filename + ".tex", i))
    return uses


def entries():
    uses = locations()
    stats, full = aggregates()
    rows, seen, meta = [], set(), {}
    for f, data, header in (
        ("numbers", paper_values.report(), True),
        ("experiments", experiment_values.report(), False),
    ):
        path = TEX / (f + ".tex")
        doc = path.read_text("utf8")
        check(doc == data.tex(header=header), "stale LaTeX " + f)
        lines = {
            match.group(1): i
            for i, line in enumerate(doc.splitlines(), 1)
            if (match := re.match(r"\\recordvalue\{([^}]+)\}", line))
        }
        check(set(lines) == data.rows.keys(), "source definitions")
        for k, (shown, annotation) in data.rows.items():
            check(k in uses and k not in seen, "unused or duplicate " + k)
            seen.add(k)
            if k in stats:
                desc, raw, fmt = stats[k]
                check(shown == getattr(paper_values, fmt)(str(raw)), "aggregate")
                source = "results/cohort.csv"
                q = dict(
                    source=source,
                    line="",
                    field=desc,
                    filters="all rows",
                    raw=str(raw),
                    conversion=fmt,
                )
            else:
                q = data.lookups[k].copy()
                source = q["source"]
            if source not in meta:
                doc = (ROOT / source).read_bytes()
                lines_count = len(doc.decode("utf8").splitlines())
                meta[source] = (
                    hashlib.sha256(doc).hexdigest(),
                    list(csv.DictReader(io.StringIO(doc.decode("utf8")))),
                )
                check(lines_count == len(meta[source][1]) + 1, "multi-line data in " + source)
            digest, table = meta[source]
            if q["line"]:
                check(q["raw"] == table[q["line"] - 2][q["field"]], "mismatched input " + source)
            check(source == annotation.split()[0], "source annotation")
            sections = " | ".join(dict.fromkeys(v[0] for v in uses[k]))
            use = " ".join(f"{file}#L{line}" for _, file, line in uses[k])
            q["conversion"] = DESCRIPTION[q["conversion"]]
            rows.append(
                dict(
                    name=k,
                    value=shown,
                    section=sections,
                    **q,
                    definition=f + ".tex#L" + str(lines[k]),
                    used=use,
                    table_sha256=digest,
                )
            )
    check(seen == uses.keys() and set(FEATURED) <= seen, "article inputs")
    lookup = {r["name"]: r for r in rows}
    check(full == int(lookup["complete"]["value"]), "complete sample")
    return [lookup[n] for n in FEATURED] + [r for r in rows if r["name"] not in FEATURED]


def render(items):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, items[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(items)
    template = Path(__file__).with_name("number_index.html.in").read_text("utf8")
    check(template.count("@@RECORDS@@") == 1, "HTML data")
    script = json.dumps(items, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return {
        "number-index.csv": buffer.getvalue(),
        "number-index.html": template.replace("@@RECORDS@@", script),
    }


if __name__ == "__main__":
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument("--verify", action="store_true")
    command.add_argument("--output", type=Path, default=ROOT)
    args = command.parse_args()
    vals = entries()
    if not args.verify:
        args.output.mkdir(parents=True, exist_ok=True)
    for name, content in render(vals).items():
        file = args.output / name
        if args.verify:
            check(content.encode("utf8") == file.read_bytes(), "stale " + name)
        else:
            file.write_bytes(content.encode("utf8"))
    print(len(vals), "numerical inputs from", len({r["source"] for r in vals}), "tables")
