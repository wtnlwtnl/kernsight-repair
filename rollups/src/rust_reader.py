"""Read public Rust rollup summaries and fetch a comparison only when selected."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import runpy
import sys
from collections import defaultdict
from pathlib import Path

from display_extract import TABLE, parse
from records import DIMS, ROOT, X86, check

adviser = runpy.run_path(str(ROOT / "triage.py"))
SHA = re.compile("[a-f0-9]{40}")
ReaderError = (ValueError, KeyError, TypeError, OSError, RuntimeError)


def roster(body):
    text = body.partition("Failed merges")[0]
    names = [int(n) for n in re.findall(r"(?m)^[ \t]*-[ \t]+(?:rust-lang/rust)?#(\d+)\b", text)]
    check(len(set(names)) == len(names) > 0, "no unambiguous successful roster")
    return names


def summaries(parent, members, comments):
    from panel import BOT, parse_table

    tables = {}
    replies = defaultdict(list)
    check(SHA.fullmatch(parent), "invalid parent")
    for p in sorted(comments, key=lambda post: (post["created_at"], post["id"])):
        body = p["body"] or ""
        author = p["user"]["login"]
        if author in BOT and "Perf builds for each rolled up PR" in body:
            root, builds = parse_table(body)
            if root == parent and set(builds) == set(members) and all(builds.values()):
                tables[tuple(builds[n] for n in members)] = p["id"]
        if author == "rust-timer":
            for n, section in TABLE.findall(body):
                replies[int(n)].append((p["id"], section))
    check(len(tables) == 1, "need one unambiguous complete unrolled-build table")
    ((versions, table),) = tables.items()
    check(parent not in versions and len(set(versions)) == len(versions), "duplicate version")
    result = []
    for n, sha in zip(members, versions, strict=True):
        matching = []
        for pid, section in replies[n]:
            try:
                r = parse(section, parent, sha)
            except ValueError:
                r = ("unparsed", None, None)
            if r is not None:
                matching.append((pid, r))
        if len(matching) == 1:
            pid, (status, a, b) = matching[0]
        else:
            pid = None
            status = "ambiguous" if matching else "absent"
            a = b = None
        result.append(
            dict(
                member=n, version=sha, table=table, comment=pid, status=status, primary=a, secondary=b
            )
        )
    return result


def key_name(parts):
    return json.dumps(parts, ensure_ascii=False, separators=(",", ":"))


def decode(raw, pr, parent, end, whole):
    import msgpack

    doc = msgpack.unpackb(raw, strict_map_key=True)
    check(doc["a"]["commit"] == parent and doc["b"]["commit"] == end, "different commit")
    check(
        doc["is_contiguous"] is True
        and doc["b"]["pr"] == pr
        and doc["b"]["type"] == ("master" if whole else "try"),
        "version is not a contiguous PR comparison",
    )
    cats = {}
    for r in doc["compile_benchmark_metadata"]:
        check(r["name"] not in cats, "duplicate benchmark metadata")
        cats[r["name"]] = r["category"]
    values = {}
    for row in doc["compile_comparisons"]:
        if row["target"] != X86:
            continue
        parts = tuple(row[k] for k in DIMS)
        check(all(isinstance(s, str) and s for s in parts), "unexpected configuration")
        key = key_name(parts)
        check(key not in values, "duplicate key")
        d = row["comparison"]
        a, b = d["statistics"]
        check(
            all(type(v) in (float, int) and math.isfinite(v) and int(v) == v > 0 for v in (a, b))
            and type(d["is_relevant"]) is bool,
            "invalid instructions or relevance",
        )
        values[key] = (cats.get(parts[0]), int(a), d["is_relevant"] and b > a)
    check(values, "no x86-64 measurements")
    return values


def report(whole, headers, load, goal, trust, budget, witnesses=False):
    """Callback load(member, version) is the only source of individual outcomes."""
    targets = {"primary": [], "secondary": []}
    for key, (cat, _, rise) in sorted(whole.items()):
        if rise:
            check(cat in targets, "unclassified alert")
            targets[cat].append(key)
    wanted = targets["primary"] + targets["secondary"]
    check(wanted, "no flagged increase on this architecture")

    def row(h):
        a, b = h["primary"], h["secondary"]
        return dict(id=str(h["member"]), counts=[a, b] if None not in (a, b) else None)

    state = dict(targets=targets, rows=[row(h) for h in headers])
    refs = {r["id"]: (r, h) for r, h in zip(state["rows"], headers, strict=True)}
    visited = []
    result = None
    problem = None
    while True:
        result = adviser["advise"](state, goal, trust, witnesses=witnesses)
        if result["stop"] or len(visited) >= budget:
            break
        name = result["next"]
        r, h = refs[name]
        check("matches" not in r, "repeated query")
        try:
            values = load(h["member"], h["version"])
            check(
                all(k in values and values[k][:2] == whole[k][:2] for k in wanted),
                "incomplete or incompatible parent values or categories",
            )
        except ReaderError as exc:
            problem = f"Could not verify member {name}. {exc}"
            break
        visited.append(h["member"])
        r["matches"] = [k for k in wanted if values[k][2]]
    return dict(state=state, visited=visited, advice=result, problem=problem)


def live(pr, goal="gain", trust="verified", budget=4, witnesses=False):
    import urllib.request

    seen = []

    def retrieve(url, payload=None):
        post = None if payload is None else json.dumps(payload).encode("ascii")
        headers = {"User-Agent": "rollup-study-reader/1.0", "Accept": "application/vnd.github+json"}
        if post:
            headers.update({"Content-Type": "application/json", "Accept": "application/octet-stream"})
        req = urllib.request.Request(url, headers=headers, data=post)
        with urllib.request.urlopen(req, timeout=45) as f:
            check(f.url == url and f.status == 200, "unexpected response")
            result = f.read(12_000_001)
        check(len(result) <= 12_000_000, "reply too large")
        seen.append(
            dict(
                url=url, payload=payload, bytes=len(result), sha256=hashlib.sha256(result).hexdigest()
            )
        )
        return result

    return {**read_rollup(pr, retrieve, goal, trust, budget, witnesses), "requests": seen}


def read_rollup(pr, retrieve, goal="gain", trust="verified", budget=4, witnesses=False):
    """Apply the public reader to an online or recorded transport."""
    from github_events import TITLE
    from perf import METRIC

    def github(endpoint):
        return json.loads(retrieve("https://api.github.com/repos/rust-lang/rust/" + endpoint))

    pull = github(f"pulls/{pr}")
    check(
        pull["number"] == pr and pull["merged"] and TITLE.search(pull["title"]),
        "expected a merged Rust rollup",
    )
    end = pull["merge_commit_sha"]
    check(SHA.fullmatch(end), "invalid merge hash")
    commit = github("commits/" + end)
    check(commit["sha"] == end and commit["parents"], "missing merge record")
    parent = commit["parents"][0]["sha"]
    names = roster(pull["body"])
    size = TITLE.search(pull["title"])
    check(
        size and int(size.group(1)) == len(names) and pr not in names, "roster does not match title"
    )
    comments = []
    for page in range(1, 11):
        reply = github(f"issues/{pr}/comments?per_page=100&page={page}")
        check(isinstance(reply, list), "comments unavailable")
        comments.extend(reply)
        if len(reply) < 100:
            break
    check(pull["comments"] == len(comments) == len({r["id"] for r in comments}), "incomplete thread")
    listing = summaries(parent, names, comments)

    def load(n, version):
        check(SHA.fullmatch(version), "invalid version")
        raw = retrieve(
            "https://perf.rust-lang.org/perf/get", {"start": parent, "end": version, "stat": METRIC}
        )
        return decode(raw, n, parent, version, n == pr)

    base = load(pr, end)
    response = report(base, listing, load, goal, trust, budget, witnesses)
    return dict(
        event=pr,
        base=parent,
        merge=end,
        headers=listing,
        assumptions="Recorded instruction flags, comparable parent values and the selected bounds on unopened rows. Unopened measurements were not verified.",
        **response,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rollup", type=int)
    parser.add_argument(
        "--budget", type=int, default=4, help="maximum member comparisons after the whole"
    )
    parser.add_argument("--goal", choices=adviser["GOALS"], default="gain")
    parser.add_argument("--trust", choices=adviser["TRUST"], default="verified")
    parser.add_argument("--witnesses", action="store_true")
    parser.add_argument("--state", type=Path, help="also write a new file for triage.py")
    a = parser.parse_args()
    if not (0 < a.rollup and 0 <= a.budget <= 64):
        parser.error("use a positive PR number and a budget from 0 to 64")
    try:
        data = live(a.rollup, a.goal, a.trust, a.budget, a.witnesses)
        if a.state:
            with a.state.open("x", encoding="utf-8") as f:
                print(json.dumps(data["state"], indent=2), file=f)
        print(json.dumps(data, indent=2))
    except ReaderError as exc:
        parser.error(str(exc))
    return 0 if data["advice"]["stop"] else 2


if __name__ == "__main__":
    sys.exit(main())
