"""Validate component identities and contrast four installations of each tests-only pair."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from pathlib import Path

from control_repeats import BASE, clears
from decisions import cost
from records import check, rows
from score import write
from transport import CONTROLS, HERE, command

OUT = BASE / "exchange"
ORDERS = ("pp", "pt", "tp", "tt")
PAIRS = {
    "diagonal": ("tt", "pp"),
    "compiler_p": ("tp", "pp"),
    "compiler_t": ("tt", "pt"),
    "library_p": ("pt", "pp"),
    "library_t": ("tt", "tp"),
}
BLOBS = ("blob-binary", "blob-string")


def blob_digests():
    size = 30 * 1024 * 1024

    def repeat(pattern):
        block = pattern * 4096
        h = hashlib.sha256()
        for _ in range(size // len(block)):
            h.update(block)
        h.update(block[: size % len(block)])
        return h.hexdigest()

    return dict(
        zip(BLOBS, map(repeat, (bytes(range(256)), b"abcdefghijklmnopqrstuvwxy")), strict=True)
    )


def selected():
    group = [r for r in rows(HERE / "results/test_selection.csv") if r["scenario"] == "full"]
    check([r["event"] for r in group] == ["163661", "164355", "166004", "166924"], "full inputs")
    return group


def originals(item):
    result = {}
    for label, role in (("p", "p"), ("t", "t" + item["member"])):
        original = json.loads(
            (BASE / "observations" / (item["event"] + "-" + role + ".json")).read_bytes()
        )
        check(
            original["sha"] == item["sha_" + label] and original["cell"] == int(item["cell"]),
            "installation",
        )
        result[label] = original
    check(
        command(result["p"], item, True) == command(result["t"], item, True),
        "control command mismatch",
    )
    return result


def order(event):
    seq = list(ORDERS)
    random.Random("swap-components-" + str(event)).shuffle(seq)
    return seq


def identity(rec, item, label, source):
    check(
        rec["event"] == int(item["event"])
        and rec["cell"] == int(item["cell"])
        and rec["label"] == label
        and rec["position"] == order(item["event"]).index(label) + 1,
        "wrong task",
    )
    check(len(rec["cpu"]) == 1 and rec["controls"] == CONTROLS, "uncontrolled run")
    c, library = label
    for key in ("input", "source", "compiler", "cargo", "valgrind"):
        check(rec[key] == source[c][key], "identity mismatch: " + key)
    check(rec["versions"] == [source[x]["sha"] for x in label], "versions")
    check(rec["packages"] == {x: source[x]["archives"] for x in sorted(set(label))}, "digests")
    check(
        rec["install"]["bin"] == rec["components"][c]["bin"]
        and rec["install"]["driver"] == rec["components"][c]["driver"]
        and rec["install"]["llvm"] == rec["components"][c]["llvm"]
        and rec["install"]["tools"] == rec["components"][c]["tools"]
        and rec["install"]["lib"] == rec["components"][library]["lib"],
        "wrong exchange",
    )
    check(
        set(rec["components"]) == {"p", "t"}
        and all(
            set(g) == {"bin", "driver", "llvm", "tools", "lib"}
            and all(re.fullmatch("[0-9a-f]{64}", h) for h in g.values())
            for g in rec["components"].values()
        ),
        "component digests",
    )
    if rec["status"] == "incompatible":
        check(
            c != library
            and not rec["runs"]
            and rec["stage"] in ("cargo", "compiler")
            and re.fullmatch("[a-f0-9]{64}", rec["diagnostic"])
            and rec["codes"]
            and all(re.fullmatch(r"E[0-9]{4}", v) for v in rec["codes"]),
            "incomplete failed preflight",
        )
        return None
    check(rec["status"] == "accepted" and rec["native_ok"], "missing compatibility test")
    expected = blob_digests() if item["benchmark"] == "include-blob" else {}
    check(rec["blobs"] == expected, "generated input changed")
    check(command(rec, item, True) == command(source[c], item, True), "changed command")
    return cost(rec["runs"])


def comparisons(counts):
    for contrast, (left, right) in PAIRS.items():
        r = dict(contrast=contrast, left=left, right=right)
        if counts.get(left) is None or counts.get(right) is None:
            yield r | dict(available=0, median_bp="", range_bp="", median20="", range20="")
        else:
            a, b = counts[left], counts[right]
            yield r | dict(
                available=1,
                median_bp=10000 * (a.mid - b.mid) / b.mid,
                range_bp=10000 * (a.low - b.high) / b.high,
                median20=int(clears(a.mid, b.mid, 20)),
                range20=int(clears(a.low, b.high, 20)),
            )


def compare_sections(item, path, components):
    data = json.loads(path.read_bytes())
    check(
        data["event"] == int(item["event"]) and data["components"] == components,
        "different installation in section records",
    )
    p, t = data["sections"]["p"], data["sections"]["t"]
    for tag, entry in (("p", p), ("t", t)):
        check(set(entry) == {"rustc", "driver", "llvm"}, "executables")
        for name, file in entry.items():
            check(
                "/" not in file["name"] and re.fullmatch("[a-f0-9]{64}", file["sha256"]), "bad binary"
            )
            intervals = []
            for section in file["sections"].values():
                start = section["offset"]
                end = start + section["size"]
                check(
                    0 <= start < end <= file["bytes"]
                    and re.fullmatch("[a-f0-9]{64}", section["sha256"]),
                    "bad section record",
                )
                check(all(start >= b or end <= a for a, b in intervals), "overlap")
                intervals.append((start, end))
            if name == "driver":
                digest = hashlib.sha256(
                    ("lib/" + file["name"] + " " + file["sha256"] + "\n").encode()
                ).hexdigest()
                check(digest == components[tag]["driver"], "wrong driver")
    for name in ("rustc", "driver", "llvm"):
        a, b = p[name], t[name]
        x, y = (e["sections"][".text"] for e in (a, b))
        yield dict(
            binary=name,
            file_same=int(a["sha256"] == b["sha256"]),
            text_same=int(x["sha256"] == y["sha256"]),
            p_text=x["size"],
            t_text=y["size"],
            text_change=y["size"] - x["size"],
            p_all=sum(v["size"] for v in a["sections"].values()),
            t_all=sum(v["size"] for v in b["sections"].values()),
        )


def analyze(folder, sections, partial=False):
    sizes = []
    tasks, detail, systems = [], [], []
    for item in selected():
        event = item["event"]
        source = originals(item)
        counts = {}
        components = None
        base = dict(
            event=event, cell=item["cell"], member=item["member"], benchmark=item["benchmark"]
        )
        for name in order(event):
            path = folder / f"{event}-{name}.json"
            if partial and not path.exists():
                continue
            rec = json.loads(path.read_bytes())
            vals = identity(rec, item, name, source)
            if components is None:
                components = rec["components"]
            check(rec["components"] == components, "installation changed")
            counts[name] = vals
            tasks.append(
                base
                | dict(
                    label=name,
                    position=rec["position"],
                    cpu=rec["cpu"][0],
                    status=rec["status"],
                    codes=" ".join(rec.get("codes", [])),
                    low=vals.low if vals else "",
                    mid=vals.mid if vals else "",
                    high=vals.high if vals else "",
                )
            )
        if len(counts) < 4:
            check(partial, "missing system")
            continue
        sizes.extend(
            base | r for r in compare_sections(item, sections / (event + ".json"), components)
        )
        systems.append(
            base
            | {
                k + "_same": int(components["t"][k] == components["p"][k])
                for k in ("bin", "driver", "llvm", "tools", "lib")
            }
        )
        detail.extend(base | r for r in comparisons(counts))
    summary = []
    for name in PAIRS:
        cases = [r for r in detail if r["contrast"] == name]
        valid = [r for r in cases if r["available"]]
        summary.append(
            dict(
                contrast=name,
                tasks=len(cases),
                available=len(valid),
                median20=sum(r["median20"] for r in valid),
                range20=sum(r["range20"] for r in valid),
            )
        )
    return dict(
        exchange_tasks=tasks,
        exchange_sections=sizes,
        exchange_contrasts=detail,
        exchange_systems=systems,
        exchange_summary=summary,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=OUT)
    p.add_argument("--output", type=Path, default=HERE / "results")
    p.add_argument("--sections", type=Path, default=BASE / "components")
    p.add_argument("--partial", action="store_true")
    a = p.parse_args()
    if a.partial and a.output.resolve() == (HERE / "results").resolve():
        p.error("Use a separate scratch directory for partial analyses")
    for name, table in analyze(a.observed, a.sections, a.partial).items():
        if table:
            write(a.output / (name + ".csv"), table)
        print(name, len(table))
