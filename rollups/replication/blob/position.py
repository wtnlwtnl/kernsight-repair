"""Run the fixed size contrasts under Callgrind on the original CI compilers."""

import argparse
import json
import os
import re
from pathlib import Path

from assets import sha256
from decoder import body, output
from rerun import stamp
from runner import VERSION_CONTROLS, call, capture, digest, env_for, fresh, setup, toolchain

from blob_inputs import NAME, SETTINGS, data, hashes
from merge_blob import CI
from position_cost import FLAGS, FORECAST, TRIALS, inventory, parse, reference, targets
from records import ROOT, check


def identify(root, n, k):
    [driver] = (root / "sysroot/lib").glob("librustc_driver-*.so")
    expected, functions = inventory(n, k)
    check(sha256(driver) == expected, "compiler binary")
    names = {symbol: [] for _, symbol, _ in functions}
    for text in output("nm", "-S", "--defined-only", driver).splitlines():
        q = text.split()
        if len(q) == 4 and q[2] in ("t", "T") and q[3] in names:
            names[q[3]].append((int(q[0], 16), int(q[1], 16)))
    locations = {}
    for i, (_, symbol, info) in enumerate(functions):
        [(address, size)] = names[symbol]
        check(size == info["bytes"] and body(driver, address, size) == info["code"], "code changed")
        locations[i] = address
    sites = {
        name: [locations[d["piece"]] + x for x in d["offsets"]] for name, d in targets(n, k).items()
    }
    return driver.name, sites


def profile(lab, root, leaf, driver, sites, setting):
    with fresh(root / "measurement") as work:
        (work / "out").mkdir()
        trace = work / "record"
        log = work / "log"
        cmd = [
            lab / "vg/usr/bin/valgrind",
            *FLAGS,
            "--callgrind-out-file=" + str(trace),
            "--log-file=" + str(log),
            root / "sysroot/bin/rustc",
            *leaf["args"],
        ]
        t = stamp()
        call(cmd, root / "project", leaf["env"])
        stop = stamp()
        check(any((work / "out").glob("*.rmeta")), "missing metadata")
        with trace.open(errors="replace") as source:
            total, covered, charges = parse(source, driver, set().union(*sites.values()))
        match = re.search(r"Collected\s*:\s+([\d,]+)", log.read_text())
        check(match and int(match[1].replace(",", "")) == total, "log total")
        counts = {name: [charges[x] for x in group] for name, group in sites.items()}
        return dict(
            setting=setting,
            started=t,
            finished=stop,
            trace=sha256(trace),
            total=total,
            driver_total=covered,
            counts=counts,
        )


def measure(lab, out, n, k, bridge, sizes):
    expected = reference(n, k, bridge)
    path = out / f"{n}-{k}.json"
    if path.is_file():
        check(json.loads(path.read_bytes())["source"] == expected, "changed compiler")
        return
    print(stamp(), n, k, "staging", flush=True)
    with fresh(lab / "task") as root:
        packages = toolchain(root, expected["sha"], expected["archives"])
        driver, sites = identify(root, n, k)
        env = env_for(lab, root)
        env.update(VERSION_CONTROLS, CARGO_NET_OFFLINE="true")
        args, leaf = capture(lab, root, dict(profile="check", scenario="full", benchmark=NAME), env)
        source = dict(
            sha=expected["sha"],
            archives=packages,
            compiler=call([root / "sysroot/bin/rustc", "-vV"], root, env).stdout,
            source=digest(lab / "benchmarks" / NAME),
            cargo=call([lab / "cargo-bin/bin/cargo", "--version"], root, env).stdout.strip(),
            valgrind=call([lab / "vg/usr/bin/valgrind", "--version"], root, env).stdout.strip(),
            controls=VERSION_CONTROLS,
            tool=leaf["tool"],
            cargo_args=args,
            argv=[x.replace(str(lab), "$LAB") for x in leaf["args"]],
        )
        check(expected == source, "compiler or invocation")
        check(all(leaf["env"][x] == v for x, v in VERSION_CONTROLS.items()), "version controls")
        state = dict(
            event=n,
            role=k,
            source=source,
            driver=inventory(n, k)[0],
            flags=FLAGS,
            hashes=sizes,
            cpu=sorted(os.sched_getaffinity(0)),
            runs=[],
        )
        dest = Path(leaf["env"]["OUT_DIR"])
        check(dest.resolve() == dest and dest.is_relative_to(root), "wrong project directory")
        values = (dest / "blob-binary", dest / "blob-string")
        for f, ref in zip(values, ("binary30", "ascii30"), strict=True):
            check(not f.is_symlink() and sha256(f) == sizes[ref], "generated inputs")
        progress = path.with_suffix(".progress")
        if progress.is_file():
            previous = json.loads(progress.read_bytes())
            state["runs"] = previous["runs"]
            check(
                state == previous
                and [q["setting"] for q in state["runs"]] == TRIALS[n][: len(state["runs"])],
                "resume",
            )
        for setting in TRIALS[n][len(state["runs"]) :]:
            b, t, kind = SETTINGS[setting]
            for f, version, length in zip(values, ("binary", kind), (b, t), strict=True):
                f.write_bytes(data(version, length))
                check(sha256(f) == sizes[version + str(length)], "input bytes")
            result = profile(lab, root, leaf, driver, sites, setting)
            state["runs"].append(result)
            tmp = path.with_suffix(".part")
            tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
            tmp.replace(progress)
            print(stamp(), n, k, setting, result["total"], flush=True)
        progress.replace(path)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("event", type=int, choices=TRIALS)
    p.add_argument("lab", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--bridge", type=Path, default=CI)
    a = p.parse_args()
    lab, out = a.lab.resolve(), a.out.resolve()
    check(len(os.sched_getaffinity(0)) == 1, "pin worker")
    check(
        not any(
            x.is_relative_to(y) or y.is_relative_to(x)
            for x, y in ((out, lab), (lab, ROOT), (out, ROOT))
        ),
        "separate directories",
    )
    if a.event == 163111:
        setup(lab, names={NAME})
    else:
        from bench import shim
        from revisions import MARKER, mark

        mark(lab)
        check(
            (lab / ".bridge").read_text() == MARKER and os.environ["KSR_ROLLUP"] == "166613",
            "use the #166613 comparison lab",
        )
        shim(lab, 1)
    out.mkdir(exist_ok=True, parents=True)
    sizes = hashes()
    for n, k in FORECAST:
        if n == a.event:
            measure(lab, out, n, k, a.bridge, sizes)
