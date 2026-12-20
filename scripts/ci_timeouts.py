"""Audit public CI limits as passive data. Do not run or expand workflow expressions."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import quote

import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "manifests/ci-timeouts.json"
PROJECTS = (
    "pytest-dev/pytest",
    "sympy/sympy",
    "numpy/numpy",
    "pandas-dev/pandas",
    "pydata/xarray",
    "django/django",
    "OSGeo/PROJ",
    "duckdb/duckdb",
    "pola-rs/polars",
    "google/brotli",
)
QUERIES = (
    '"timeout-minutes" "step timeout"',
    '"timeout-minutes" "step-level"',
    '"timeout-minutes" "increase" "step"',
    '"timeout-minutes" "remove" "step"',
)
LETTERS = "ABCDEFGHIJKLMN"
COUNTS = (6, 7, 3, 0, 1, 3, 2, 10, 5, 0, 10, 10, 10, 10)
SUFFIX = " is:public committer-date:2025-01-01..2026-10-31"
COMMIT = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/commit/([a-f0-9]{40})")
GIT = re.compile(r"[a-f0-9]{40}")
SHA = re.compile(r"[a-f0-9]{64}")
WORKFLOW = re.compile(r"\.github/workflows/[^/]+\.ya?ml", re.IGNORECASE)
KEY = "timeout-minutes"


def queries():
    defaults = {"sort": "best-match", "topn": 10}
    return [
        {"query": "timeout" + SUFFIX, "repository_full_name": repo, **defaults} for repo in PROJECTS
    ] + [{"query": q + SUFFIX, **defaults} for q in QUERIES]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class Unsupported(ValueError):
    """An ambiguity in a file cannot be read as absence of a change."""


def plain(node):
    if not isinstance(node, yaml.ScalarNode):
        raise Unsupported("non-scalar")
    return node.value


def mapping(node):
    if not isinstance(node, yaml.MappingNode):
        raise Unsupported("not a mapping")
    result = {}
    for k, v in node.value:
        name = plain(k)
        if name in result or name == "<<":
            raise Unsupported("duplicate or merge")
        result[name] = v
    return result


def nested(node):
    if isinstance(node, yaml.SequenceNode):
        return [nested(v) for v in node.value]
    if isinstance(node, yaml.MappingNode):
        return {k: nested(v) for k, v in mapping(node).items()}
    return plain(node)


def steps(job):
    if "steps" not in job:
        return []
    if not isinstance(job["steps"], yaml.SequenceNode):
        raise Unsupported("indirect steps")
    return [mapping(item) for item in job["steps"].value]


def minutes(node, step):
    if KEY not in node:
        return None
    value = node[KEY]
    if (
        not isinstance(value, yaml.ScalarNode)
        or value.style
        or not re.fullmatch(r"[1-9][0-9]{0,8}", value.value)
        or step
        and int(value.value) > 360
    ):
        return "indirect"
    return int(value.value)


def identity(step, field):
    x = step.get(field)
    if isinstance(x, yaml.ScalarNode) and x.value.strip() and "\u0024{{" not in x.value:
        return x.value
    return ""


def join(a, b):
    """Match unique step ids first. Names cannot join different explicit ids."""
    left, right = set(range(len(a))), set(range(len(b)))
    pairs = []
    for key in ("id", "name"):
        x, y = ([identity(step, key) for step in v] for v in (a, b))
        counts = Counter(x), Counter(y)
        for i, value in enumerate(x):
            if i not in left or not value or counts[0][value] != 1 or counts[1][value] != 1:
                continue
            j = y.index(value)
            if j not in right:
                continue
            old, new = identity(a[i], "id"), identity(b[j], "id")
            if old and new and old != new:
                continue
            left.remove(i)
            right.remove(j)
            pairs.append((i, j, key, value))
    return pairs, left, right


def program(step):
    # Keep hashes, not shell text, credentials or evaluated inputs.
    terms = {k: nested(step[k]) for k in ("run", "uses", "with") if k in step}
    if ("run" in terms) == ("uses" in terms):
        return None
    return digest(terms)


def jobs(text):
    if len(text) > (2 << 20):
        raise Unsupported("large workflow")
    if any(
        isinstance(tok, yaml.tokens.AliasToken) for tok in yaml.scan(text, Loader=yaml.BaseLoader)
    ):
        raise Unsupported("alias")
    document = mapping(yaml.compose(text, Loader=yaml.BaseLoader))
    if "jobs" not in document:
        raise Unsupported("no jobs")
    return {name: mapping(job) for name, job in mapping(document["jobs"]).items()}


def analyze(before, after):
    old, new = jobs(before), jobs(after)
    diagnostics = Counter()
    changes = []
    diagnostics["unmatched_jobs"] = len(old.keys() ^ new.keys())
    for job in sorted(old.keys() & new.keys()):
        a, b = steps(old[job]), steps(new[job])
        pairs, left, right = join(a, b)
        diagnostics["matched_steps"] += len(pairs)
        for sides, sequence, dangling in [("old", a, left), ("new", b, right)]:
            diagnostics["unmatched_" + sides] += len(dangling)
            diagnostics["unmatched_" + sides + "_with_limit"] += sum(
                KEY in sequence[i] for i in dangling
            )
        parent = [minutes(old[job], False), minutes(new[job], False)]
        for i, j, field, value in pairs:
            x, y = minutes(a[i], True), minutes(b[j], True)
            if "indirect" in (x, y):
                diagnostics["indirect_step"] += 1
                continue
            if x == y:
                continue
            if "indirect" in parent:
                diagnostics["indirect_job"] += 1
                continue
            if None in parent:
                diagnostics["no_explicit_pair"] += 1
                continue
            if (x and x >= parent[0]) or (y and y >= parent[1]):
                diagnostics["not_inside"] += 1
                continue
            actions = [program(a[i]), program(b[j])]
            if None in actions:
                diagnostics["indirect_action"] += 1
                continue
            changes.append(
                {
                    "job": job,
                    "step": [field, value],
                    "positions": [i + 1, j + 1],
                    "parent": parent,
                    "local": [x, y],
                    "actions": actions,
                }
            )
    return {"changes": changes, "diagnostics": dict(sorted(diagnostics.items()))}


def inspect(before, after):
    try:
        return analyze(before, after)
    except (Unsupported, yaml.YAMLError, RecursionError) as e:
        return {"unsupported": str(e) if isinstance(e, Unsupported) else type(e).__name__}


def versions(v):
    x, y = v["local"]
    if x is None:
        return "add"
    if y is None:
        return "remove"
    return "relax" if x < y else "tighten"


def check(observation):
    if (
        not observation.get("job")
        or observation["step"][0] not in ("name", "id")
        or not observation["step"][1]
    ):
        raise ValueError("Ambiguous job or step")
    if len(observation["positions"]) != 2 or min(observation["positions"]) < 1:
        raise ValueError("Invalid position")
    p = observation["parent"]
    local = observation["local"]
    if len(p) != 2 or len(local) != 2 or local[0] == local[1]:
        raise ValueError("Need different limits")
    for limit, total in zip(local, p, strict=True):
        if (
            type(total) is not int
            or total <= 0
            or limit is not None
            and (type(limit) is not int or not 0 < limit < total or limit > 360)
        ):
            raise ValueError("Not a nested change")
    if len(observation["actions"]) != 2 or not all(
        SHA.fullmatch(t) for t in observation["actions"]
    ):
        raise ValueError("Invalid action signature")


def recount(doc):
    if doc["queries"] != queries():
        raise ValueError("Changed searches")
    order = [f"{k}{j + 1}" for k, n in zip(LETTERS, COUNTS, strict=True) for j in range(n)]
    if [r["id"] for r in doc["hits"]] != order:
        raise ValueError("Search result missing")
    samples = {}
    names = {}
    for title, letters in [("projects", LETTERS[:10]), ("targeted", LETTERS[10:])]:
        stat = Counter()
        seen = set()
        repos = set()
        groups = set()
        files = set()
        diagnostics = Counter()
        for row in doc["hits"]:
            tag = row["id"]
            if tag[0] not in letters:
                continue
            stat["hits"] += 1
            match = COMMIT.fullmatch(row["url"])
            if not match:
                raise ValueError("Unexpected source")
            repo, commit = match.groups()
            if title == "projects" and repo.lower() != PROJECTS[letters.index(tag[0])].lower():
                raise ValueError("Wrong project")
            repos.add(repo.lower())
            if commit in names:
                if row.get("same_as") != names[commit]["id"] or len(row) != 3:
                    raise ValueError("Wrong duplicate")
                row = names[commit]
            else:
                names[commit] = row
            if commit in seen:
                continue
            seen.add(commit)
            if (
                not GIT.fullmatch(row["parent"])
                or row["status"] != "checked"
                or row["files"] >= 300
            ):
                raise ValueError("Revisit parent or capped result")
            evidence = []
            for f in row["workflows"]:
                if not WORKFLOW.fullmatch(f["path"]) or f["status"] != "modified":
                    raise ValueError("Workflow outside the checked frame")
                stat["file_pairs"] += 1
                if not SHA.fullmatch(f["before"]) or not SHA.fullmatch(f["after"]):
                    raise ValueError("Missing source fingerprint")
                if "unsupported" in f:
                    stat["unsupported_files"] += 1
                    continue
                diagnostics.update(f["diagnostics"])
                for ch in f["changes"]:
                    check(ch)
                    groups.add(digest({k: v for k, v in ch.items() if k != "positions"}))
                    files.add((f["before"], f["after"]))
                    stat[versions(ch)] += 1
                    stat["transitions"] += 1
                    same = ch["parent"][0] == ch["parent"][1]
                    unchanged = ch["actions"][0] == ch["actions"][1]
                    stat["fixed_job_steps"] += same
                    stat["same_program_steps"] += unchanged
                    stat["both_steps"] += unchanged and same
                    evidence.append((same, unchanged))
            stat["workflow_commits"] += bool(row["workflows"])
            stat["positive_commits"] += bool(evidence)
            stat["fixed_job_commits"] += any(x for x, y in evidence)
            stat["same_program_commits"] += any(y for x, y in evidence)
            stat["both_commits"] += any(x and y for x, y in evidence)
        samples[title] = {
            **stat,
            "distinct": len(seen),
            "repos": len(repos),
            "positive_file_pairs": len(files),
            "groups": len(groups),
            "diagnostics": dict(diagnostics),
        }
    return samples


def from_cache(folder, tag, i, key):
    stored = json.loads((folder / f"{tag}-{i}.json").read_text())
    payload = stored[key]
    if stored["id"] != tag or stored["index"] != i or payload["encoding"] != "utf-8":
        raise ValueError("Different source snapshot")
    raw = payload["text"].encode("utf-8")
    source = b"blob " + str(len(raw)).encode() + b"\x00" + raw
    if hashlib.sha1(source, usedforsecurity=False).hexdigest() != payload["oid"]:
        raise ValueError(f"Unexpected file contents at {tag}-{i}, {key}")
    return raw


def materialize(folder):
    """Convert a connector export into a compact ledger without retaining workflow text."""
    data = json.loads((folder / "ordered.json").read_text())
    meta = json.loads((folder / "compare.json").read_text())
    second = json.loads((folder / "check.json").read_text())
    seen = {}
    for hit in data["hits"]:
        tag = hit["id"]
        del hit["repo"]
        key = hit.pop("sha")
        if key in seen:
            hit["same_as"] = seen[key]
            continue
        seen[key] = tag
        hit.update(meta[tag])
        if (
            second[tag]["status"] != "checked"
            or [f["path"] for f in hit["workflows"]] != second[tag]["workflows"]
        ):
            raise ValueError("First-parent comparison differs from commit listing")
        for i, f in enumerate(hit["workflows"]):
            del f["changes"]
            contents = []
            for k in ("before", "after"):
                raw = from_cache(folder, tag, i, k)
                f[k] = hashlib.sha256(raw).hexdigest()
                contents.append(raw.decode("utf-8"))
            f.update(inspect(*contents))
    data["result"] = recount(data)
    return data


def audit(doc, folder=None):
    n = 0
    for row in doc["hits"]:
        if "same_as" in row:
            continue
        repo, sha = COMMIT.fullmatch(row["url"]).groups()
        for i, f in enumerate(row["workflows"]):
            values = []
            for key, rev in [("before", row["parent"]), ("after", sha)]:
                if folder is None:
                    url = f"https://raw.githubusercontent.com/{repo}/{rev}/{quote(f['path'])}"
                    response = requests.get(url, timeout=40)
                    response.raise_for_status()
                    raw = response.content
                else:
                    raw = from_cache(folder, row["id"], i, key)
                if hashlib.sha256(raw).hexdigest() != f[key]:
                    raise ValueError(f"File changed for {row['id']} {i} {key}")
                values.append(raw.decode("utf-8"))
            actual = inspect(*values)
            expected = {
                k: v for k, v in f.items() if k not in ("before", "after", "path", "status")
            }
            if expected != actual:
                raise ValueError(f"Classifications changed for {row['id']} {i}")
            n += 1
    return n


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--verify-source", action="store_true", help="Fetch pinned YAML files and reparse"
    )
    cli.add_argument("--cache", type=Path, help="Use the original local connector exports instead")
    args = cli.parse_args()
    doc = json.loads(LEDGER.read_text())
    result = recount(doc)
    if result != doc["result"]:
        raise ValueError("Different deadline changes")
    if args.verify_source or args.cache:
        print(audit(doc, args.cache), "verified file pairs")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
