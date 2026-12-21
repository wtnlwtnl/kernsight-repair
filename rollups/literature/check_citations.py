"""Compare local citations with recorded bibliographic fields and optionally check PDF links.

This is a check on this study's flat BibTeX dialect, not a general parser.
The input metadata and exceptions are described in literature/README.md.
"""

from __future__ import annotations

import argparse
import csv
import re
import unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARTICLE = HERE.parent / "manuscript"
ISSUE = {
    "aga": {"year": "2022", "volume": "48", "pages": "5102-5119"},
    "cpkit": {"pages": "1-19"},
    "binseg": {"pages": "507-512"},
}


def norm(text):
    clean = text.replace(r"\c c", "c").replace(r"\textmu", "mu")
    clean = clean.replace("µ", "mu").replace("μ", "mu")
    plain = unicodedata.normalize("NFKD", clean).encode("ascii", errors="ignore").decode()
    return re.sub("[^a-z0-9]", "", plain.lower())


def entries():
    bib = (ARTICLE / "rollups.bib").read_text()
    seen = {}
    for key, data in re.findall(r"@[a-z]+\{([^,]+),(.*?)\n\}", bib, re.S):
        fields = re.findall(r"  (\w+) = \{(.*?)\},?\n", data + "\n")
        if key in seen or len(fields) != len(dict(fields)):
            raise ValueError("Duplicate " + key)
        seen[key] = dict(fields)
    if len(seen) != len(re.findall(r"^@", bib, re.M)):
        raise ValueError("Unparsed entry")
    return seen


def check(key, fields, row):
    def same(label, a, b):
        if a != b:
            raise ValueError(f"{key} {label} | {a} | {b}")

    url = "https://doi.org/" + fields["doi"] if "doi" in fields else fields["url"]
    same("link", url.lower(), row["url"].lower())
    same("title", norm(fields["title"]), norm(row["title"]))
    names = [norm(a.split(",")[0]) for a in fields["author"].split(" and ")]
    same("family names", names, [norm(x) for x in row["family"].split(" | ")])
    if "journal" in fields:
        same("journal", norm(fields["journal"]), norm(row["venue"]))
    values = row | ISSUE.get(key, {})
    if fields["year"] not in values["year"].split(" | "):
        raise ValueError("Different year " + key)
    for tag, col in (("volume", "volume"), ("number", "issue"), ("pages", "pages")):
        if tag in fields:
            same(
                tag,
                fields[tag].replace("--", "-"),
                values[col] or (row["number"] if tag == "pages" else ""),
            )
    return url


def verify(pdf=None):
    with (HERE / "metadata.csv").open(newline="", encoding="utf8") as f:
        records = list(csv.DictReader(f))
    bibliography = entries()
    if Counter(x["key"] for x in records) != Counter(bibliography.keys()):
        raise ValueError("Metadata and bibliography have different keys")
    links = {check(x["key"], bibliography[x["key"]], x) for x in records}
    if len({x.casefold() for x in links}) != len(records):
        raise ValueError("Duplicate identifier")
    source = "\n".join(x.read_text() for x in ARTICLE.glob("*.tex"))
    cited = {
        k.strip()
        for group in re.findall(r"\\cite[tp]?(?:\[[^]]*\])*\{([^}]+)\}", source)
        for k in group.split(",")
    }
    if cited != set(bibliography):
        raise ValueError(f"Citation inventory {cited ^ set(bibliography)}")
    preprints = set(re.findall(r"\\href\{(https://arxiv.org/abs/[0-9.v]+)\}", source))
    print(
        "Cited entries",
        dict(Counter(r["source"] for r in records)),
        "in-text preprints",
        len(preprints),
    )
    if pdf:
        import fitz

        with fitz.open(pdf) as doc:
            urls = {link.get("uri") for page in doc for link in page.get_links()}
        missing = (links | preprints) - urls
        if missing:
            raise ValueError(f"Missing PDF links {sorted(missing)}")
        print("All recorded identifiers and in-text preprints are linked in the PDF.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdf", type=Path, help="check PDF annotations as well (needs PyMuPDF)")
    verify(p.parse_args().pdf)
