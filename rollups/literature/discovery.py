"""Verify 61 bounded Crossref result lists or save a new, independent snapshot."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import html
import io
import json
import re
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = Path(__file__).resolve().parent


def require(ok, description):
    if not ok:
        raise ValueError(description)


def extract(name, hits):
    def item(i, r):
        title = (r.get("title") or [""])[0]
        title = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", title)).split())
        return dict(
            query=name,
            rank=str(i),
            doi=r["DOI"].lower().strip(),
            year=str(r["published"]["date-parts"][0][0]),
            title=title,
        )

    return [item(i, r) for i, r in enumerate(hits, 1)]


def csv_data(records):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, records[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return buffer.getvalue().encode("utf8")


def checksum(records):
    return hashlib.sha256(csv_data(records)).hexdigest()


def themes(title):
    """A title-based way to inspect nearby work. Never a claim of exclusion."""
    title = re.sub(r"[^\w]+", " ", title).lower()

    def rx(p):
        return bool(re.search(p, title))

    if rx(
        r"rustc perf|(?:rust|rustc) (?:compil|perform)|(?:compil\w*|performance) (?:of |in )?rust\b"
    ):
        yield "rust"
    if rx(r"culprit|batch\w*|bisection|bisect\w*|merge queue|rollup") and rx(
        r"commit|regress|software|testing|fault|pull request|build|bug|integration|compil|flaky|version"
    ):
        yield "batch"
    if rx(r"performance (?:bug|regression|anomal|degrad)|perf(?:ormance)? (?:change|alert)") and rx(
        r"bise|find|locali|batch|merg|multipl|introduc|induc|test|diagnos|bug|regression|detect|triage|alert"
    ):
        yield "performance"
    if (
        rx(r"performance|optimi[sz]ation")
        and rx(r"fix(?:ing|es)? |repair|revert|patch|rollback")
        and rx(
            r"program|code|commit|bug|software|change|regress|test|performance fix|performance patch"
        )
    ):
        yield "repair"


def inspect(records):
    indexed = defaultdict(list)
    for r in records:
        indexed[r["doi"]].append(r)
    result = []
    for doi, rows in sorted(indexed.items()):
        r = next((x for x in rows if x["title"]), rows[0])
        categories = " ".join(themes(r["title"]))
        if categories:
            result.append(
                dict(
                    year=r["year"],
                    topic=categories,
                    doi=doi,
                    title=r["title"],
                    source=" ".join(x["query"] + "#" + x["rank"] for x in rows),
                )
            )
    return sorted(result, key=lambda r: (-int(r["year"]), r["doi"]))


def save(folder, queries, records):
    (folder / "queries.csv").write_bytes(csv_data(queries))
    with (folder / "hits.csv.gz").open("wb") as out:
        with gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as z:
            z.write(csv_data(records))
    output = inspect(records)
    if output:
        (folder / "titles.csv").write_bytes(csv_data(output))


def verify(folder=BASE):
    queries = list(csv.DictReader(io.StringIO((folder / "queries.csv").read_text(encoding="utf8"))))
    with gzip.open(folder / "hits.csv.gz", "rt", encoding="utf8") as z:
        records = list(csv.DictReader(z))
    seen = set()
    i = 0
    for q in queries:
        name = q["query"]
        require(name not in seen, "duplicate query ID")
        seen.add(name)
        n = int(q["rows"])
        subset = records[i : i + n]
        i += n
        require(
            all(
                r["query"] == name and int(r["rank"]) == j and r["doi"].startswith("10.")
                for j, r in enumerate(subset, 1)
            ),
            name + " order",
        )
        require(checksum(subset) == q["digest"], name + " listing changed")
    require(i == len(records), "unlisted record")
    hits = {r["doi"] for r in records}
    picks = inspect(records)
    require(csv_data(picks) == (folder / "titles.csv").read_bytes(), "title filter")
    print(
        len(queries),
        "queries,",
        len(records),
        "positions,",
        len(hits),
        "distinct DOIs,",
        len(hits - {r["doi"] for r in records if r["title"]}),
        "without titles",
    )
    print(
        len(picks),
        "tagged titles,",
        sum(r["year"] >= "2022" for r in picks),
        "since 2022",
        dict(Counter(t for r in picks for t in r["topic"].split())),
    )
    return queries


def followup(filename, request_count, positions, distinct):
    """Check the ranked December 22 exports separately from the earlier snapshot."""
    with (BASE / filename).open(encoding="utf8", newline="") as stream:
        records = list(csv.DictReader(stream))
    require(
        len(records) == positions and len({r["doi"].lower() for r in records}) == distinct, filename
    )
    rank = Counter()
    keys = {}
    for r in records:
        name = r["query"]
        facts = tuple(r[k] for k in ("terms", "field", "from", "through", "response_sha256"))
        rank[name] += 1
        require(r["field"] in ("query.title", "query.bibliographic"), "invalid query field")
        require(r["through"] == "2026-12-22" and r["from"] <= r["through"], "date bounds")
        require(re.fullmatch(r"[0-9a-f]{64}", r["response_sha256"]), "digest format")
        require(r["doi"].startswith("10.") and str(rank[name]) == r["rank"], "identifier or order")
        require(keys.setdefault(name, facts) == facts, "query records inconsistent")
    require(len(keys) == len({r[-1] for r in keys.values()}) == request_count, "response count")
    print(filename, request_count, "lists", positions, "positions", distinct, "distinct DOIs")


def refresh(queries, out):
    out.mkdir(parents=True, exist_ok=False)
    updated, records = [], []
    for q in queries:
        params = {
            q["via"]: q["terms"],
            "rows": q["rows"],
            "filter": "from-pub-date:" + q["start"] + ",until-pub-date:" + q["end"],
            "select": q["select"],
        }
        url = "https://api.crossref.org/works?" + urlencode(params)
        request = Request(
            url,
            headers={
                "User-Agent": "KernSight-Repair/1.0 (https://github.com/wtnlwtnl/kernsight-repair)"
            },
        )
        with urlopen(request, timeout=60) as response:
            result = json.load(response)
        rows = extract(q["query"], result["message"]["items"])
        new = dict(
            q,
            rows=len(rows),
            collected=datetime.now(timezone.utc).date().isoformat(),
            digest=checksum(rows),
        )
        records.extend(rows)
        updated.append(new)
        print(
            new["query"],
            len(rows),
            "unchanged" if new["digest"] == q["digest"] else "different",
            flush=True,
        )
        time.sleep(3)
    save(out, updated, records)
    verify(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--refresh", type=Path, help="query Crossref and save into a new directory")
    opts = p.parse_args()
    qs = verify()
    followup("dec22.csv", 9, 181, 173)
    followup("builds.csv", 13, 194, 177)
    followup("containment.csv", 11, 242, 234)
    if opts.refresh:
        refresh(qs, opts.refresh)
