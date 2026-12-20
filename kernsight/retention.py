"""Matched two-service contracts and a finite, contrast-specific rollback experiment."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from .sql_checks import Check, digest
from .sql_guards import LEFT, MINMAX

SEED = 19208724
PHASES = {"confirm": (16, 12), "assess": (20, 11)}
VERSIONS = {
    MINMAX: ("base", "candidate", "2", "3", "guard"),
    LEFT: ("base", "candidate", "guard"),
}
STAGES = ("Q", "P")


def _op(name, stage, setup, query, count, expected):
    return Check(name, stage, setup, query, count, len(expected) * count, digest(expected * count))


def extremes(rng):
    n = rng.randrange(16384, 32768)
    phase = rng.randrange(4)
    direction = rng.choice((-1, 1))
    fn = rng.choice((min, max))
    groups = rng.sample(range(16), 4)
    multiplier = 2 * rng.randrange(1, 32768) + 1
    shift = rng.randrange(65537)
    fill = f"WITH RECURSIVE nums(i) AS (VALUES(1) UNION ALL SELECT i+1 FROM nums WHERE i<{n}) "
    setup = (
        "CREATE TABLE categories(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);"
        "INSERT INTO categories VALUES(1,'keep'),(2,'Lorem'),(3,'Ipsum'),(4,'other');"
        "CREATE TABLE events(id INTEGER PRIMARY KEY,channel INT NOT NULL,ts INT NOT NULL);"
        + fill
        + f"INSERT INTO events SELECT i,1+((4*{n}+{phase}+{direction}*i)%4),i*10 FROM nums;"
    )
    query = (
        f"SELECT {fn.__name__}(events.id) FROM events JOIN categories "
        "ON events.channel=categories.id WHERE categories.name NOT IN ('Lorem','Ipsum');"
    )
    best = fn(i for i in range(1, n + 1) if (phase + direction * i) % 4 in (0, 3))
    q = _op(MINMAX, "Q", setup, query, 80, [(best,)])
    setup = (
        "CREATE TABLE f(g INT NOT NULL,v INT NOT NULL);"
        + fill
        + f"INSERT INTO f SELECT i%16,(i*{multiplier}+{shift})%65537 FROM nums;"
        "CREATE INDEX ix ON f(g,v);"
    )
    subset = ",".join(str(i) for i in groups)
    query = f"SELECT {fn.__name__}(v) FROM f INDEXED BY ix WHERE g IN ({subset});"
    best = fn((i * multiplier + shift) % 65537 for i in range(1, n + 1) if i % 16 in groups)
    p = _op(MINMAX, "P", setup, query, 80, [(best,)])
    return q, p


def rowids(rng):
    n = rng.randrange(750, 1250)
    stride = rng.randrange(1, 6)
    offset = rng.randrange(113)
    residue = rng.randrange(7)
    setup = (
        "CREATE TABLE t(a INTEGER PRIMARY KEY);"
        f"WITH RECURSIVE nums(i) AS (VALUES(1) UNION ALL SELECT i+1 FROM nums WHERE i<{n}) "
        f"INSERT INTO t SELECT i*{stride}+{offset} FROM nums;"
        f"CREATE VIEW v(b) AS SELECT a FROM t WHERE a%7<>{residue};"
    )
    tail = f" ORDER BY t.a LIMIT 5 OFFSET {n - 5};"
    keys = [stride * i + offset for i in range(n - 4, n + 1)]
    expected = [(k, k if k % 7 != residue else None) for k in keys]
    q = _op(LEFT, "Q", setup, "SELECT t.a,v.b FROM t LEFT JOIN v ON t.a=v.b" + tail, 30, expected)
    p = _op(
        LEFT,
        "P",
        setup,
        f"SELECT t.a,r.a FROM t LEFT JOIN t r ON t.a=r.a AND r.a%7<>{residue}" + tail,
        30,
        expected,
    )
    return q, p


def requests():
    """The versions change order, but share the operations, order and input in a request."""
    for phase, (n, _) in PHASES.items():
        for i in range(n):
            for case, fn in ((MINMAX, extremes), (LEFT, rowids)):
                label = f"{SEED}/{case}/{phase}/{i}"
                ops = list(fn(random.Random(label + "/data")))
                arms = list(VERSIONS[case])
                random.Random(label + "/versions").shuffle(arms)
                random.Random(label + "/stages").shuffle(ops)
                yield case, phase, i, tuple(arms), tuple(ops)


@dataclass(frozen=True)
class Cost:
    q: int
    p: int

    def __post_init__(self):
        if any(type(x) is not int or x <= 0 for x in (self.q, self.p)):
            raise ValueError("Expected two measured positive integer costs")

    @property
    def total(self):
        return self.q + self.p

    def components(self):
        return self.total, self.q, self.p


@dataclass(frozen=True)
class Meets:
    saving: bool
    job: bool
    recovery_stage: bool
    retained_stage: bool

    @property
    def recovery(self):
        return self.saving and self.job and self.recovery_stage

    @property
    def retention(self):
        return self.recovery and self.retained_stage


def meets(parent: Cost, installed: Cost, proposed: Cost) -> Meets:
    return Meets(
        5 * proposed.total < 4 * installed.total,
        2 * proposed.total <= 3 * parent.total,
        2 * proposed.q <= 3 * parent.q,
        2 * proposed.p <= 3 * installed.p,
    )


def contrasts(case, measures: Mapping[str, Cost]):
    """Only complete valid rows may enter. A static exclusion is not a timing miss."""
    if (
        case not in VERSIONS
        or set(measures) != set(VERSIONS[case])
        or not all(isinstance(m, Cost) for m in measures.values())
    ):
        raise ValueError("No vote on a missing, invalid or unexpected measure")
    tested = {k: meets(measures["base"], measures["candidate"], v) for k, v in measures.items()}
    votes = {"G_retains": tested["guard"].retention}
    if case == MINMAX:
        votes.update(
            B_misses_recovery=not tested["2"].recovery,
            AB_recovers=tested["3"].recovery,
            AB_loses_P=not tested["3"].retained_stage,
        )
    return votes


def conjunction(case, phase, rows):
    """Each marginal must pass. No majority for their intersection is implied."""
    n, k = PHASES[phase]
    if len(rows) != n:
        raise ValueError("Use the complete preset schedule")
    valid = [contrasts(case, r) for r in rows if r is not None]
    names = list(contrasts(case, {key: Cost(1, 1) for key in VERSIONS[case]}))
    support = {name: sum(r[name] for r in valid) for name in names}
    return {
        "required": k,
        "scheduled": n,
        "valid": len(valid),
        "support": support,
        "joint": sum(all(row.values()) for row in valid),
        "conjunction": len(valid) == n and min(support.values()) >= k,
    }
