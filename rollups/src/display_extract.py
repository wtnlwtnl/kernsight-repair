"""Extract bot command types and post-result counts from the original private HTTP caches."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from records import ROOT, check, rows
from score import write

LIMIT = "2026-12-21T00:00:00Z"
CATEGORIES = ("primary", "secondary")
ACTION = re.compile(r"^[ \t]*@rust-timer[ \t]+(triage|build)\b([^\r\n]*)", re.M | re.I)
TABLE = re.compile(
    r"<!-- rust-timer:triage-body-start-pr-(\d+) -->(.*?)<!-- rust-timer:triage-body-end-pr-\1 -->",
    re.S,
)
HEADING = re.compile(
    r"^### \[Instruction count\]\(https://perf\.rust-lang\.org/compare\.html\?start=([a-f0-9]{40})&end=([a-f0-9]{40})&stat=instructions:u(?:&tab=compile)?\)[ \t]*$",
    re.M,
)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def actions(body):
    for match in ACTION.finditer(body):
        tag, args = match.groups()
        if tag.lower() == "build":
            yield "build"
        elif re.match(r"^\s*all\b", args, re.I):
            yield "all"
        else:
            yield "triage"


def parse(body, parent, version):
    text = body.replace("\r\n", "\n")
    for heading in HEADING.finditer(text):
        if heading.groups() != (parent, version):
            continue
        content = re.split(r"^### ", text[heading.end() :], maxsplit=1, flags=re.M)[0].strip()
        if content.startswith("This perf run didn't have relevant results for this metric."):
            return "none", 0, 0
        v = {}
        for line in content.splitlines():
            cells = [s.strip() for s in line.split("|")]
            if len(cells) != 6 or not cells[1].lower().startswith("regressions"):
                continue
            mat = re.search(r"\((primary|secondary)\)", cells[1], re.I)
            if mat and re.fullmatch(r"\d+|-", cells[4]):
                key = mat[1].lower()
                check(key not in v, "duplicated cells")
                v[key] = int(cells[4]) if cells[4] != "-" else 0
        if set(v) == set(CATEGORIES):
            return "counts", v["primary"], v["secondary"]
        return "unparsed", None, None
    return None


def comments(cache, n):
    start = cache / "gh/comments"
    paths = sorted(start.glob(f"{n}-*.json"))
    check(paths, "missing merge thread")
    data = []
    for p in paths:
        data.extend(json.loads(p.read_bytes()))
    check(len(data) == len({p["id"] for p in data}), "duplicate post")
    return sorted(
        (c for c in data if c["created_at"] < LIMIT), key=lambda c: (c["created_at"], c["id"])
    )


def choose(m, cache, parent, version, structured):
    for source in ("thread", "member"):
        candidates = structured.get(m, [])
        if source == "member":
            c = json.loads((cache / f"members/{m}.json").read_bytes())
            candidates = [
                (p["createdAt"], p["databaseId"], "", p["body"])
                for p in c["notifications"]
                if p["createdAt"] < LIMIT and "Finished benchmarking commit" in p["body"]
            ]
        for created, comment, updated, part in sorted(candidates):
            data = parse(part, parent, version)
            if data is None:
                continue
            how, a, b = data
            return source, comment, created, updated, digest(part), how, a, b
    for created, comment, updated, part in sorted(structured.get(m, [])):
        if f"Queued {version} with parent {parent}" in part:
            return "thread", comment, created, updated, digest(part), "pending", None, None
    return "absent", None, None, None, None, "absent", None, None


def extract(cache, root, window):
    table = "results/cohort.csv" if window == "main" else "results/panels.csv"
    complete = {int(r["event"]) for r in rows(root / table) if int(r["complete"]) and int(r["d"]) > 0}
    events = {int(r["event"]): r for r in rows(root / "archive/events.csv")}
    members = {n: [] for n in events}
    for r in rows(root / "archive/members.csv"):
        members[int(r["event"])].append(r)
    actions_table = []
    display = []
    for n, e in sorted(events.items()):
        blocks = {}
        command_ids = set()
        for c in comments(cache, n):
            author = c["user"]["login"]
            text = c["body"] or ""
            if author not in ("rust-bors[bot]", "rust-timer"):
                for i, tag in enumerate(actions(text), 1):
                    command_ids.add(c["id"])
                    actions_table.append(
                        dict(
                            window=window,
                            event=n,
                            comment=c["id"],
                            created=c["created_at"],
                            updated=c["updated_at"],
                            line_index=i,
                            command=tag,
                            body_digest=digest(text),
                        )
                    )
            if author == "rust-timer" and n in complete:
                for m, part in TABLE.findall(text):
                    blocks.setdefault(int(m), []).append(
                        (c["created_at"], c["id"], c["updated_at"], part)
                    )
        check(len(command_ids) == int(e["commands"]), f"different command inventory {n}")
        if n in complete:
            for r in members[n]:
                m = int(r["member"])
                site, comment, created, updated, h, status, a, b = choose(
                    m, cache, e["base"], r["version"], blocks
                )
                display.append(
                    dict(
                        window=window,
                        event=n,
                        member=m,
                        base=e["base"],
                        version=r["version"],
                        site=site,
                        comment=comment,
                        created=created,
                        updated=updated,
                        section_digest=h,
                        status=status,
                        primary=a,
                        secondary=b,
                    )
                )
    return actions_table, display


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("main", type=Path)
    p.add_argument("later", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    check(not a.output.resolve().is_relative_to(ROOT), "use a fresh location")
    primary = extract(a.main, ROOT, "main")
    later = extract(a.later, ROOT / "later", "later")
    for i, name in enumerate(("commands", "display")):
        data = primary[i] + later[i]
        write(a.output / (name + ".csv"), data)
        print(name, len(data))
