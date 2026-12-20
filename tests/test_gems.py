"""No interpreter build, external input, subprocess or network needed here."""

import gzip
import io
import json
import tarfile
from collections import Counter
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return import_module("gem_trial")


def tar(contents):
    target = io.BytesIO()
    with tarfile.open(fileobj=target, mode="w:") as output:
        for name, raw in contents:
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            output.addfile(info, io.BytesIO(raw))
    return target.getvalue()


def test_nested_public_methods(trial):
    inner = gzip.compress(tar([("a", b"sample"), ("dir/b", b"xy" * 10300)]))
    raw = tar([("metadata.gz", b"x"), ("data.tar.gz", inner)])
    expected = trial.data.oracle(raw)
    stages = trial.gem_child.run(tarfile, raw)
    assert expected["stages"][0]["files"] == 2
    assert expected["stages"][1]["bytes"] == 20606
    assert expected["stages"][1]["squared"] == 6 * 6 + 20600**2
    for i, rec in enumerate(stages):
        assert rec["ns"] > 0
        assert rec["digest"] == expected["stages"][i]["digest"]
    for n in (0, 2):
        bad = tar([("metadata.gz", b"x")] + [("data.tar.gz", inner)] * n)
        with pytest.raises(ValueError):
            trial.data.oracle(bad)
        with pytest.raises(ValueError):
            trial.gem_child.run(tarfile, bad)


def test_input_set(trial):
    schedule = trial.schedule()
    assert Counter(x[1] for x in schedule) == {True: 32, False: 160}
    assert all((s and m == 24) or (not s and 4 <= m <= 12) for _, s, m in schedule)
    assert schedule == trial.schedule()
    base = trial.data.manifest()[0]
    assert trial.data.eligible(base) is None
    assert trial.data.eligible(dict(base, bytes=100 << 20))
    with pytest.raises(ValueError):
        trial.data.eligible(dict(base, file="../" + base["file"]))


def test_copy_projection(trial):
    source = (
        b"COPY public.other (id) FROM stdin;\n1\n\\.\n"
        b"COPY public.rubygems (id, name, indexed, extra) FROM stdin;\n1\tx\tt\tignored\n\\.\n"
        b"COPY public.gem_downloads (version_id, rubygem_id, count) FROM stdin;\n0\t1\t9\n\\.\n"
        b'COPY public.versions (id, rubygem_id, number, indexed, prerelease, platform, "position", full_name, size, sha256) FROM stdin;\n\\.\n'
    )
    rows = list(trial.data.registry.selected(io.BytesIO(source)))
    assert rows == [("rubygems", (b"1", b"x", b"t")), ("gem_downloads", (b"1", b"0", b"9"))]
    with pytest.raises(ValueError):
        list(trial.data.registry.selected(io.BytesIO(source[:-3])))


def test_episode_and_corruption(trial):
    spec = trial.data.manifest()[0]
    stages = [{"files": 2, "digest": "ok"}] * 2
    oracle = {spec["name"]: {"stages": stages}}
    modules = {k: k for k in trial.MODULES}
    times = {"7": (100, 100), "5": (100, 170), "3": (900, 100), "1": (900, 170)}

    def fake(key, flip):
        bit = int(key[5] % 2) if flip else None
        actions = list(reversed(key[-1])) if bit else key[-1]
        obs = []
        for act in actions:
            v = trial.mapping(key[4], key[5], act, key[3])
            result = [dict(x, ns=ns) for x, ns in zip(stages, times[v], strict=True)]
            obs.append(
                {
                    "arm": act,
                    "version": v,
                    "elapsed": 5000,
                    "status": "ok",
                    "metrics": {
                        "module": v,
                        "archive": spec["sha256"],
                        "rss": 200,
                        "stages": result,
                    },
                }
            )
        return {"key": key, "bit": bit, "values": obs}

    def check(runner):
        return trial.episode(0, (spec, False, 6), oracle, modules, runner)

    case, records = check(fake)
    assert case.alarm == 14 and case.results["rule"].nominal.level == 2
    assert all(v["version"] == "7" for r in records[:22] for v in r["values"])
    assert len(records) == 16 + 14 + 3 + 13 + 40
    audit = import_module("gem_study")
    inputs = {"stages": [{"squared": 10}, {"squared": 5}]}
    report = audit.audit(0, (spec, False, 6), case, records, inputs)
    group = audit.summarize([report])
    assert group["cases"] == group["difference_needed"] == 1
    assert group["comparisons"]["fixed"]["gain"] == [spec["name"]]
    assert group["methods"]["rule"]["held_five"] == 1
    assert group["methods"]["rule"]["conditional_held"] == [spec["name"]]
    assert group["methods"]["switch"]["held"] == 1
    assert group["job"]["redundant"] and not group["all"]["redundant"]
    assert group["calls"]["confirm"] == 52
    assert group["rank"]["projection"]["job"] == 1
    assert group["rank"]["source"]["job"] == 0
    it = iter(records)
    assert check(lambda k, f: next(it))[0].results == case.results
    records[-1]["values"][-1]["metrics"]["stages"][0]["digest"] = "bad"
    it = iter(records)
    bad, _ = check(lambda k, f: next(it))
    assert bad.results == case.results and bad.failure == "assess/output"
    partial = audit.audit(0, (spec, False, 6), bad, records, inputs)
    partial_main = partial["methods"]["rule"]
    assert partial_main["issued"] and not partial_main["held"]
    it = iter(records)
    records[0]["key"][0] = 3
    with pytest.raises(ValueError):
        check(lambda k, f: next(it))
    assert (
        check(lambda k, f: {"key": k, "bit": None, "interrupted": True})[0].failure
        == "warm/incomplete-block"
    )


def test_order_committed_before_launch(tmp_path, trial):
    p = tmp_path / "log"
    log = [{"key": [3], "bit": 0}, {"values": [12, 13]}, {"key": [4], "bit": 1}]
    p.write_text("".join(json.dumps(r) + "\n" for r in log))
    assert trial.replayed(p) == ([{**log[0], **log[1]}], log[-1])
    with p.open("a") as f:
        trial.append(f, {"interrupted": True})
    history, partial = trial.replayed(p)
    assert not partial and history[-1]["interrupted"]
    p.write_text("{}")
    with pytest.raises(ValueError):
        trial.replayed(p)
