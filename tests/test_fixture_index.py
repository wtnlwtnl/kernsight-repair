import itertools
from random import Random
from types import SimpleNamespace

import pytest

from kernsight.fixture_index import _FixturePrefixes, propose


def components(node):
    if not node:
        return []
    folders = node.split("/")
    return folders[:-1] + folders[-1].split("::")


def automatic(rows, node):
    return [
        value
        for base, values in rows
        if node.startswith(base) and (not base or node[len(base) : len(base) + 1] in ":/")
        for value in values
    ]


def matching(rows, node):
    target = components(node)
    return tuple(
        row for row in rows if target[: len(components(row.baseid))] == components(row.baseid)
    )


def test_two_ancestry_rules_are_distinct():
    records = [("root/x", ["folder"]), ("root", ["r"]), ("root/x:", ["colon"])]
    defs = [SimpleNamespace(baseid=base) for base, _ in records]
    idx = _FixturePrefixes(records)
    assert idx.names(records, "root/x::test") == ["folder", "r", "colon"]
    assert idx.definitions(defs, "root/x::test", components) == tuple(defs[:2])
    assert idx.names(records, "root/x::a/b") == ["folder", "r", "colon"]
    assert idx.definitions(defs, "root/x::a/b", components) == (defs[1],)


def test_incremental_fixture_registration_equivalence():
    rng = Random(12555)
    names = ["".join(t) for i in range(5) for t in itertools.product("x:/", repeat=i)]
    names += ["α/β/中", "a::b[p/q]", "a::b[/]", "p/q", "p/q/", "a::b", "zzz"]
    rows, deps = [], []
    a, b = _FixturePrefixes(rows), _FixturePrefixes(deps)
    for i in range(240):
        name = rng.choice(names)
        rows.append((name, [i, -i]))
        deps.append(SimpleNamespace(baseid=name, index=i))
        if i % 29 == 0:
            # A late plugin insert evicts this name's secondary index.
            deps.insert(i // 4, SimpleNamespace(baseid="", index=i))
            b = _FixturePrefixes(deps)
        if i == 60:
            rows, deps = rows[::-1], deps[::-1]
        if i == 146:
            del rows[50:]
            del deps[50:]
        for node in (name, name + ":arg", name + "::method", rng.choice(names)):
            assert a.names(rows, node) == automatic(rows, node)
            assert b.definitions(deps, node, components) == matching(deps, node)
    for key in names:
        assert a.names(rows, key) == automatic(rows, key)
        assert b.definitions(deps, key, lambda t: tuple(components(t))) == matching(deps, key)


def test_direct_private_rekey_is_outside_the_contract():
    defs = [SimpleNamespace(baseid="a")]
    index = _FixturePrefixes(defs)
    assert index.definitions(defs, "a", components) == tuple(defs)
    defs[0].baseid = "b"
    assert index.definitions(defs, "b", components) != matching(defs, "b")
    assert _FixturePrefixes(defs).definitions(defs, "b", components) == matching(defs, "b")


def test_preview_requires_a_pinned_manager():
    for mask in (True, 0, 1, 2, 3, 4):
        with pytest.raises(ValueError):
            propose(b"class FixtureManager: pass\n", mask)


@pytest.fixture
def trial(monkeypatch):
    import importlib
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("index_study")


def test_independent_controls_and_decisions(trial):
    from collections import Counter, defaultdict

    all_rows = list(trial.it.schedule())
    groups = defaultdict(list)
    for phase, i, (era, m, mode, label, n, seed, _) in all_rows:
        if phase in ("large", "ordinary"):
            groups[(phase, era, label, seed)].append(m)
    assert Counter(key[0] for key in groups) == {"large": 6 * 49, "ordinary": 2 * 12}
    assert len({key[3] for key in groups}) == len(groups)
    for key, rows in groups.items():
        assert Counter(rows) == Counter(trial.it.ROLES if key[0] == "large" else range(4))


def test_subset_evidence_and_late_behavior_veto(trial):
    def record(ns):
        return {"order": "ids", "ns": ns, "n": 3000, "exit": 0, "collection_errors": 0, "ran": 0}

    blocks = [
        (1000, i, {k: record(10 if k == 3 else 100) for k in trial.it.ROLES}) for i in range(49)
    ]
    guards = {str(m): {"compatible": m != 3} for m in range(4)}
    result = trial.assess(blocks, 80, guards)
    decision = result["methods"]
    assert result["held"]["3"]["minimal"]
    assert decision["split"]["horizon"] == 16
    assert decision["split"]["threshold"] == 12
    assert all(d["eligible"] == 3 and not d["after_veto"] for d in decision.values())
    for _, _, data in blocks[29:]:
        data[1]["ns"] = 5
        data[3]["order"] = "changed"
    after = trial.assess(blocks, 80, guards)
    assert after["methods"] == decision
    assert not after["held"]["3"]["minimal"]
    assert after["held"]["1"]["minimal"]
    for _, _, data in blocks[:-20]:
        data[2] = {"failure": "timeout"}
    abstain = trial.assess(blocks, 80, guards)
    assert all(v["unavailable"] and not v["eligible"] for v in abstain["methods"].values())
