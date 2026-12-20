"""Recount selected columns in the ATC 2026 Scalpel analysis workbook, without loading macros."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as xml
from zipfile import ZipFile

from package_data import obtain

REV = "dc0a2688e92f41d6133e649f632eda701bfea911"
SHA = "04c26c8a9d91e849d20803c5561e5310660940fdd5698236dba3449530e51d1c"
URL = (
    f"https://raw.githubusercontent.com/JinzeSi/Scalpel-AE/{REV}/"
    "replication%20package/(1)analysis_results/analysis_results.xlsx"
)


def extract(file):
    with ZipFile(file) as source:
        strings = xml.fromstring(source.read("xl/sharedStrings.xml"))
        words = ["".join(t.itertext()) for t in strings.findall("{*}si")]
        sheet = xml.fromstring(source.read("xl/worksheets/sheet1.xml"))
    headings = False
    known = set()
    for row in sheet.findall(".//{*}row"):
        values = {}
        for cell in row.findall("{*}c"):
            v = cell.findtext("{*}v")
            if v is not None:
                values[cell.get("r").rstrip("0123456789")] = (
                    words[int(v)] if cell.get("t") == "s" else v
                )
        if not values:
            continue
        if not headings:
            if values["K"] != "Number of relevant commits" or values["O"] != "How to fix":
                raise ValueError("Different workbook fields")
            headings = True
            continue
        number = values["A"]
        if not number or number in known:
            raise ValueError("Missing or repeated issue")
        known.add(number)
        yield {
            "system": number.split("-")[0].lower(),
            "commits": int(values["K"]) if "K" in values else None,
            "tests": values["E"] == "There are test cases",
            "rollback": values["O"] == "Roll back code",
        }


def summarize(observations):
    def count(rows):
        return {
            "n": len(rows),
            "projects": len({e["system"] for e in rows}),
            "available_tests": sum(e["tests"] for e in rows),
            "relevant_commits": dict(Counter(str(e["commits"] or "missing") for e in rows)),
        }

    return {
        "release": "10.5281/zenodo.23265238",
        "commit": REV,
        "sha256": SHA,
        "worksheet": count(observations),
        "rollback": count([e for e in observations if e["rollback"]]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/scalpel.xlsx"))
    parser.add_argument("--out", type=Path, default=Path("runs/scalpel.json"))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    actual = summarize(list(extract(obtain(args.data, URL, SHA, args.fetch))))
    if args.verify:
        if json.loads(args.out.read_text()) != actual:
            raise ValueError("Workbook counts changed")
    else:
        args.out.parent.mkdir(exist_ok=True, parents=True)
        with args.out.open("x") as f:
            f.write(json.dumps(actual, indent=2, sort_keys=True) + "\n")
    print(actual)


if __name__ == "__main__":
    main()
