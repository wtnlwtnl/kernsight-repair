"""Replay two small SQL counterexamples after the DBRegress behavior audit."""

from __future__ import annotations

import argparse
import json
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

import dbregress_behavior as behavior
import dbregress_data as data
import dbregress_trial as trial

from kernsight.sql_checks import Check, digest


@dataclass(frozen=True)
class Example:
    setup: str
    query: str
    differing: int | None

    def checks(self):
        """The correct result for either original query is the single integer 1."""
        for label, q in [
            ("original", self.query),
            ("is_one", f"SELECT 1 WHERE ({self.query}) IS 1"),
            (
                "is_other",
                f"SELECT 1 WHERE ({self.query}) IS {self.differing if self.differing is not None else 'NULL'}",
            ),
        ]:
            # On a correct execution is_one gives one row and is_other none.
            expected = [] if label == "is_other" else [(1,)]
            yield Check("example", label, self.setup, q + ";", 1, len(expected), digest(expected))


EXAMPLES = {
    "minmax-b8ba2f": Example(
        "CREATE TABLE f(g INT,v INT);INSERT INTO f VALUES(1,2),(2,1);CREATE INDEX i ON f(g,v);",
        "SELECT min(v) FROM f WHERE g IN (1,2)",
        2,
    ),
    "leftjoin-view-198b3e": Example(
        "CREATE TABLE t(g INT); INSERT INTO t VALUES(1); "
        "CREATE TABLE u(s INT); INSERT INTO u VALUES(1);",
        "SELECT (SELECT 1 FROM u LEFT JOIN (SELECT t.g AS z FROM u) q "
        "ON z=3 WHERE z IS NULL) FROM t",
        None,
    ),
}


def infer(example, answers):
    """Require agreement of the direct output and both independent row-count probes."""
    if set(answers) != {v.label for v in example.checks()}:
        raise ValueError("Incomplete example")
    observed = {}
    for key, answer in answers.items():
        if answer.get("exit") != 0:
            return "unresolved"
        raw = answer["raw"]
        observed[key] = (raw["rows"], raw["digest"])
    one = (1, digest([(1,)]))
    none = (0, digest([]))
    if observed == {"original": one, "is_one": one, "is_other": none}:
        return "1"
    if observed == {
        "original": (1, digest([(example.differing,)])),
        "is_one": none,
        "is_other": one,
    }:
        return str(example.differing) if example.differing is not None else "NULL"
    return "unresolved"


def sources(root):
    paths = [
        Path(__file__),
        Path(behavior.__file__),
        Path(behavior.sql_checks.__file__),
        root / "behavior.json",
        root / "build.json",
    ]
    return {p.name: data.digest(p.read_bytes()) for p in paths}


def execute(root, cache):
    rows = {}
    for spec, build in trial.roster(root):
        name = spec["name"]
        if name not in EXAMPLES:
            continue
        example = EXAMPLES[name]
        folder = (cache / name).resolve()
        trial.check(folder, spec, build)
        rows[name] = {a: {} for a in build["versions"]}
        with tempfile.TemporaryDirectory(dir=cache) as d:
            fixture = Path(d).resolve()
            (fixture / "setup").write_text(example.setup)
            for t in example.checks():
                (fixture / "query").write_text(t.query)
                for a, binary in build["versions"].items():
                    rows[name][a][t.label] = behavior.execute(folder, binary, fixture, t)
    return {"sources": sources(root), "results": rows}


def read(root, doc):
    if doc.get("sources") != sources(root) or set(doc["results"]) != set(EXAMPLES):
        raise ValueError("Unexpected source or query")
    study = json.loads((root / "behavior.json").read_text())["cases"]
    outcomes = {}
    for spec, build in trial.roster(root):
        name = spec["name"]
        if name not in EXAMPLES:
            continue
        case = study[name]
        measured = doc["results"][name]
        if case["outcome"] != "veto" or set(measured) != set(build["versions"]):
            raise ValueError("Expected the full set of versions for a vetoed intervention")
        ex = EXAMPLES[name]
        outcomes[name] = {
            "example": asdict(ex),
            "checks": [t.query for t in ex.checks()],
            "selected": case["proposal"],
            "values": {a: infer(ex, table) for a, table in measured.items()},
        }
    if set(outcomes) != set(EXAMPLES):
        raise ValueError("Missing example")
    return outcomes


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/dbregress"))
    cli.add_argument("--cache", type=Path, default=Path("runs/dbregress-bin"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    journal = args.out / "examples-raw.json"
    summary = args.out / "examples.json"
    if not args.verify:
        if journal.exists() or summary.exists():
            raise FileExistsError("Inspect existing examples or use --verify")
        data.save(journal, execute(args.out, args.cache))
    result = read(args.out, json.loads(journal.read_text()))
    if args.verify:
        if json.loads(summary.read_text()) != result:
            raise ValueError("Different result on the same examples")
    else:
        data.save(summary, result)
    print({k: v["values"] for k, v in result.items()})
