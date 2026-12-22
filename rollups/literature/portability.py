"""Screen the Firefox alerts table for repeated reference/endpoint/series combinations.

Source of derived counts: Besbes et al., DOI 10.5281/zenodo.15465568 (CC BY 4.0).
See the attribution and scope in the adjacent README. No participant data is needed.
"""

import argparse
import csv
import gzip
import hashlib
import io
import re
from collections import defaultdict
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = "463d48b7df08aad0ee9432322a1ee5adea30700ef6f9f590ac9209b7eaf9f784"
EDGES = HERE / "moz-edges.csv.gz"
SUMMARY = HERE / "mozilla.csv"
FIELDS = ("repo", "previous", "end", "series", "regression")


def require(ok, what):
    if not ok:
        raise ValueError(what)


def derived(source):
    """Drop text and identifiers, retaining the equality relations only."""
    raw = source.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == SOURCE, "not the pinned alerts_data.csv")
    table = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    seen = set()
    revisions, signatures = {}, {}
    rows = []
    for row in table:
        key = int(row["single_alert_id"].removesuffix(".0"))
        require(key not in seen, "duplicate alert")
        seen.add(key)
        repo = row["alert_summary_repository"]
        start = row["alert_summary_prev_push_revision"]
        end = row["alert_summary_revision"]
        direction = row["single_alert_is_regression"]
        require(re.fullmatch("[a-z-]+", repo), "unknown repository code")
        require(all(re.fullmatch("[a-f0-9]{40}", x) for x in [start, end]), "revision")
        require(direction in {"True", "False"}, "regression field")
        sid = int(row["signature_id"])
        rows.append(
            (
                repo,
                revisions.setdefault(start, len(revisions) + 1),
                revisions.setdefault(end, len(revisions) + 1),
                signatures.setdefault(sid, len(signatures) + 1),
                int(direction == "True"),
            )
        )
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(sorted(rows))
    return out.getvalue().encode()


def archive():
    raw = gzip.decompress(EDGES.read_bytes())
    table = csv.reader(io.StringIO(raw.decode(), newline=""))
    require(tuple(next(table)) == FIELDS, "schema")
    rows = [(r, int(a), int(b), int(k), int(d)) for r, a, b, k, d in table]
    require(rows == sorted(rows) and len(rows) == 17989, "row coverage")
    require(len({x[3] for x in rows}) == 5655 and all(x[-1] in (0, 1) for x in rows), "series")
    return raw, rows


def screen(rows, place, flags):
    groups = defaultdict(lambda: defaultdict(set))
    n = 0
    for repo, a, b, k, d in rows:
        if place != "all" and place != repo:
            continue
        if flags == "regression" and not d:
            continue
        n += 1
        groups[repo, a][b].add(k)
    total = two_others = shared = two_shared = non_nested = 0
    for ends in groups.values():
        for target, keys in ends.items():
            hits = [keys & v for y, v in ends.items() if y != target and not keys.isdisjoint(v)]
            total += 1
            two_others += len(ends) >= 3
            shared += bool(hits)
            two_shared += len(hits) >= 2
            non_nested += any(u - v and v - u for u, v in combinations(hits, 2))
    return dict(
        repository=place,
        alerts=flags,
        rows=n,
        groups=len(groups),
        targets=total,
        two_others=two_others,
        shared=shared,
        two_shared=two_shared,
        non_nested=non_nested,
    )


def self_test():
    # T = {1, 2}, A = {1}, B = {2}, C = {1, 2}. C can hide a qualifying pair.
    rows = [("repo", 10, e, s, 1) for e, s in [(20, 1), (20, 2), (30, 1), (40, 2), (50, 1), (50, 2)]]
    require(screen(rows, "all", "regression")["non_nested"] == 2, "missed incomparable pair")
    altered = rows[:3] + [
        ("repo", 11, 40, 2, 1),
        ("different", 10, 40, 2, 1),
        ("repo", 10, 40, 2, 0),
        ("repo", 10, 50, 1, 1),
        ("repo", 10, 50, 2, 1),
        rows[0],
    ]
    report = screen(altered, "all", "regression")
    require(report["non_nested"] == 0 and report["two_shared"] == 3, "nested or inconsistent keys")
    require(screen(altered, "repo", "both")["non_nested"] == 2, "wrong direction")


def main():
    self_test()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="optional original alerts_data.csv")
    parser.add_argument("--export", action="store_true", help="regenerate the derived files")
    parser.add_argument("--copy", type=Path, help="write a new summary from the decoded rows")
    args = parser.parse_args()
    source = derived(args.source) if args.source else None
    if args.export:
        require(source is not None, "export requires the complete source")
        EDGES.write_bytes(gzip.compress(source, mtime=0))
    raw, rows = archive()
    if source is not None:
        require(raw == source, "derived rows differ")
    results = [screen(rows, p, f) for p in ("all", "autoland") for f in ("regression", "both")]
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=list(results[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(results)
    answer = buf.getvalue()
    if args.export:
        SUMMARY.write_bytes(answer.encode())
    require(SUMMARY.read_bytes() == answer.encode(), "results differ")
    if args.copy:
        with args.copy.open("xb") as f:
            f.write(answer.encode())
    print(answer, end="")


if __name__ == "__main__":
    main()
