"""Build all 16 Rust subsets and preserve separate, hashed compiler snapshots."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from html.parser import HTMLParser
from pathlib import Path

from assets import TARGET, sha256
from measure import details, install, system, workspace
from rerun import stamp
from revisions import HERE, ORDER, REPEAT, TEST, acquire, audit, mark, select, setup
from runner import call
from trees import build, fingerprint, inputs_tree
from workloads import prefetch

from quartets import STUDY
from records import check


class DocEntries(HTMLParser):
    """Collect names, links and summary text in rustdoc's item table."""

    def __init__(self):
        super().__init__()
        self.inside = False
        self.active = None
        self.entries = []
        self.notes = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "dl" and "item-table" in dict(attrs).get("class", "").split():
            self.inside = True
        if not self.inside:
            return
        if tag in {"dt", "dd"}:
            self.active = tag
            (self.entries if tag == "dt" else self.notes).append("")
        if tag == "a" and self.active == "dt":
            self.links.append(dict(attrs).get("href", ""))

    def handle_endtag(self, tag):
        if tag == "dl":
            self.inside = False
        if tag in {"dt", "dd"}:
            self.active = None

    def handle_data(self, data):
        if self.inside and self.active:
            (self.entries if self.active == "dt" else self.notes)[-1] += data


def inspect_page(html):
    page = DocEntries()
    page.feed(html)
    page.close()

    def tidy(seq):
        return [" ".join(x.split()) for x in seq]

    entries, notes = tidy(page.entries), tidy(page.notes)
    link = page.links == ["struct.Type.html"] and entries == ["Type"] and len(notes) == 1
    return dict(
        entries=entries,
        summaries=notes,
        links=page.links,
        structure=link,
        preserved=link and notes == ["foo bar baz"],
    )


def reexports(lab, sysroot, env):
    with workspace(lab / "reexports") as work:
        data = lab / "whole" / TEST
        path = sysroot / "bin"

        def run(tool, *opts):
            return call([path / tool, "--edition=2021", "-Zthreads=1", *opts], work, env)

        src = "transient-reexports.rs"
        run("rustc", data / "auxiliary/transient-reexports-dep.rs", "--crate-type=rlib")
        run("rustc", data / "auxiliary" / src, "--crate-type=rlib", "-L", ".")
        run("rustdoc", data / src, "-L", ".")
        page = work / "doc/foo/index.html"
        result = inspect_page(page.read_text())
        check(result["entries"] and result["summaries"], "review rustdoc output format")
        result["index_sha256"] = sha256(page)
        return result


def inspect_sysroot(lab, sysroot):
    env = system(lab)
    r = {}
    for cmd in ("rustc", "rustdoc") if STUDY.main else ("rustc",):
        v = call([sysroot / "bin" / cmd, "-vV"], lab, env)
        check(TARGET in v.stdout, "compiler host")
        r[cmd] = v.stdout
    return dict(
        tools=r,
        binaries=details(sysroot, with_rustdoc=STUDY.main),
        witness=reexports(lab, sysroot, env) if STUDY.main else None,
    )


def store_json(target, record):
    tmp = target.with_suffix(".partial")
    tmp.write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")
    tmp.replace(target)


def pack(lab, label, output, bins, jobs, *, selector=select):
    target = output / (label + ".json")
    sealed = bins / (label + ".tar.zst")
    if target.is_file():
        r = json.loads(target.read_bytes())
        check(r["source"]["label"] == label and sha256(sealed) == r["pack"], "snapshot changed")
        return
    print(stamp(), "building", label, flush=True)
    rec = selector(lab, label)
    rec.update(started=stamp(), jobs=jobs, cores=sorted(os.sched_getaffinity(0)))
    build(lab, jobs, with_rustdoc=STUDY.main)
    rec["ended"] = stamp()
    check(fingerprint(inputs_tree(lab / "source")) == rec["tree"], "mutation during build")
    with workspace(lab / "frozen") as installed:
        install(lab / "source/build" / TARGET / "stage1", installed, with_rustdoc=STUDY.main)
        result = inspect_sysroot(lab, installed)
        tmp = sealed.with_suffix(".partial")
        subprocess.run(["tar", "--zstd", "-cf", tmp, "-C", installed, "bin", "lib"], check=True)
        tmp.replace(sealed)
        result.update(source=rec, pack=sha256(sealed), bytes=sealed.stat().st_size)
    store_json(target, result)
    print(
        stamp(),
        "snapshot",
        label,
        (result["witness"] or {}).get("preserved"),
        result["bytes"],
        flush=True,
    )


def prepare_lab(lab, archives):
    acquire(lab, archives)
    check(audit(lab) == json.loads((HERE / "trees.json").read_bytes()), "source lock")
    setup(lab)
    mark(lab)


def run(lab, output, bins, archives, jobs, include):
    check(bins != output and lab not in (bins, output), "use separate directories")
    for path in (output, bins):
        path.mkdir(exist_ok=True, parents=True)
    prepare_lab(lab, archives)
    fetched = False
    for label in ORDER + [REPEAT]:
        if include and label not in include:
            continue
        pack(lab, label, output, bins, jobs)
        if not fetched:
            prefetch(lab, lab / "source/build" / TARGET / "stage0/bin/rustc")
            fetched = True


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("bins", type=Path)
    p.add_argument("--archives", type=Path)
    p.add_argument("--only", nargs="+", choices=ORDER + [REPEAT])
    p.add_argument("--jobs", type=int, default=2)
    a = p.parse_args()
    run(a.lab.resolve(), a.output.resolve(), a.bins.resolve(), a.archives, a.jobs, a.only)
