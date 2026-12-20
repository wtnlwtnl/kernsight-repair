"""Select isolated relaxations and count literal name collisions in the same files."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from time import monotonic

import workflow_history as wh
import workflow_syntax as syntax


def edits(root):
    rows = []
    with gzip.open(root / "workflow-history/transitions.jsonl.gz", "rt") as fh:
        for row in map(json.loads, fh):
            for i, kind, old, new, step in row["strict"] or []:
                if kind not in ("increase", "remove"):
                    continue
                keys = (
                    "repo",
                    "commit",
                    "file",
                    "blob",
                    "date",
                    "outer",
                    "job",
                    "literal_job_name",
                )
                rows.append(
                    {k: row[k] for k in keys}
                    | {"index": i, "kind": kind, "old": old, "new": new, "step": step}
                )
    selected = [x for x in rows if x["step"] and x["literal_job_name"]]
    if (
        len(rows) != 784
        or len({(x["repo"], x["commit"]) for x in selected}) != 81
        or len({x["repo"] for x in selected}) != 50
    ):
        raise ValueError("Different opportunity frame")
    return rows


def roster(rows):
    keys = defaultdict(set)
    for x in rows:
        if x["step"] and x["literal_job_name"]:
            keys[x["repo"], x["commit"]].add(x["file"])
    return [[r, c, sorted(files)] for (r, c), files in sorted(keys.items())]


def collisions(raw, targets):
    doc = syntax.capture(raw)
    old = syntax.old
    tree = syntax.yaml.compose(raw.decode("utf-8-sig"), Loader=syntax.LOADER)
    names = Counter()
    for k, node in old.mapping(old.mapping(tree)["jobs"]).items():
        try:
            spec = old.mapping(node)
            display = old.identity(spec, "name") if "name" in spec else k
            names[syntax.name_id(display)] += 1
        except old.Unsupported:
            raise ValueError("Unknown job display names") from None
    rows = []
    for idx, t in targets:
        job = doc.jobs[t["job"]]
        step = job.steps[t["index"]]
        if (
            job.name != t["literal_job_name"]
            or step.name != t["step"]
            or job.limit != t["outer"]
            or step.limit != t["new"]
        ):
            raise ValueError("Wrong target step")
        rows.append([idx, names[job.name], sum(x.name == step.name for x in job.steps)])
    return rows


def inspect(rows, tar):
    targets = defaultdict(list)
    for i, r in enumerate(rows):
        if r["step"] and r["literal_job_name"]:
            targets[bytes.fromhex(r["blob"])].append((i, r))
    print("Source files required", len(targets))
    result = {}
    then = monotonic()
    for j, (digest, data) in enumerate(wh.contents(tar), 1):
        if j % 500000 == 0:
            print(j, len(result), round(monotonic() - then, 1), flush=True)
        if digest not in targets:
            continue
        if digest.hex() in result or data is None:
            raise ValueError("Repeated or missing workflow")
        result[digest.hex()] = collisions(data, targets[digest])
    if len(result) != len(targets):
        raise ValueError("Incomplete corpus")
    return result


def validate(rows, mapping):
    present = {}
    for digest, group in mapping.items():
        if not group:
            raise ValueError("Empty record")
        for i, j, k in group:
            if (
                type(i) is not int
                or i in present
                or i < 0
                or digest != rows[i]["blob"]
                or type(j) is not int
                or type(k) is not int
                or min(j, k) < 1
            ):
                raise ValueError("Bad counts")
            present[i] = (j, k)
    if set(present) != {i for i, x in enumerate(rows) if x["step"] and x["literal_job_name"]}:
        raise ValueError("Missing name checks")
    return present


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/late-steps"))
    cli.add_argument("--tar", type=Path)
    cli.add_argument("--roster", action="store_true")
    cli.add_argument("--verify", action="store_true")
    arg = cli.parse_args()
    rows = edits(arg.root)
    if arg.roster:
        print(json.dumps(roster(rows)))
    else:
        p = arg.out / "names.json"
        if not arg.tar and not arg.verify:
            cli.error("Supply --tar or --verify")
        original = json.loads(p.read_text()) if arg.verify else {}
        data = inspect(rows, arg.tar) if arg.tar else original
        counts = validate(rows, data)
        print(len(rows), len(counts), Counter(counts.values()))
        if arg.verify:
            if original != data:
                raise ValueError("Source counts changed")
        else:
            arg.out.mkdir(parents=True, exist_ok=True)
            with p.open("x") as fh:
                json.dump(data, fh, sort_keys=True, indent=2)
                fh.write("\n")
