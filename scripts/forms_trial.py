"""Natural Django candidate follow-up. Configuration and limits in docs/forms.md."""

from __future__ import annotations

import argparse
import json
import random
import time
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import django_trial as dj
import forms_backend as f

from kernsight import choiceguard, matched, pilot, source_edits

SEED = 413021
ROLES = ("new", "leaf", "pairs", "combined", "old", "legacy")
FAMILY = (1, 2, 3)
ROOT = Path(__file__).resolve().parents[1]
SESSIONS = 3
STATUS = {"ok", "skipped", "failure", "error", "unexpected_success", "expected_failure"}
PANELS = (f.CONTROL, f.TARGET)


def revision():
    return f.db.signature(
        (
            f.GUARDS,
            f.__file__,
            f.WORKER,
            dj.__file__,
            __file__,
            matched.__file__,
            choiceguard.__file__,
            source_edits.__file__,
            pilot.__file__,
        )
    )


def prerequisites(folder):
    doc = dj.read(folder / "django.json.gz")
    prior = dj.rebuild(doc)
    (row,) = [
        v
        for v in prior["records"]
        if v["revision_hi"] == f.TARGET and v["method"] == "time_selectdatewidget"
    ]
    selected = {
        v["revision_hi"]
        for v in prior["records"]
        if not v.get("failed") and v["methods"]["joint"]["confirmed"] == 1
    }
    if (
        selected != set(PANELS)
        or row["methods"]["joint"]["retained"] != 1
        or prior["panels"][str(f.CONTROL)]["compatible"]
    ):
        raise ValueError("The motivating result has changed. Reassess the case selection.")
    return {
        "count": row["number_after"],
        "limit_ns": row["reference_ns"] * 1.5,
        "benchmark": doc["benchmark"],
        "environment": doc["environment"],
    }


def schedule():
    rng = random.Random(SEED)
    tests = [rng.getrandbits(32) for _ in range(2)]
    challenge = rng.getrandbits(32)
    trials = []
    for _ in range(SESSIONS):
        hash_seed = rng.getrandbits(32)
        start = rng.sample(ROLES, len(ROLES))
        shifted = [1, 2, 4, 8] * 5
        rng.shuffle(shifted)
        calls = []
        for section, sizes in [
            ("preheat", [None] * 3),
            ("decision", [None] * 16),
            ("same", [None] * 20),
            ("years", shifted),
        ]:
            for size in sizes:
                calls.append([section, size, rng.sample(ROLES, len(ROLES))])
        trials.append([hash_seed, start, calls])
    if len(set(tests + [challenge] + [t[0] for t in trials])) != SESSIONS + 3:
        raise ValueError("Interpreter seeds must be distinct")
    return tests, challenge, trials


def measure(exe, roots, bench, plan, calls):
    seed, start, stream = plan
    records = []
    with ExitStack() as stack:
        drivers = {}
        for name in start:
            worker = stack.enter_context(f.client("dates", exe, roots[name], bench, seed))
            if worker.ask("load", f.METHOD) != f.METHOD:
                raise RuntimeError("Cannot prepare the selected method")
            drivers[name] = worker
        for command in stream:
            _, years, order = command
            values = [drivers[name].ask("batch", [calls, years]) for name in order]
            records.append([command, values])
    return [seed, start, records]


def run_interval(exe, roots, metadata, suite, bench, high, count):
    tests, challenge, sessions = schedule()
    records = []
    if high == f.TARGET:
        records = [measure(exe, roots, bench, s, count) for s in sessions]
    paired = {}
    for name, root in roots.items():
        paired[name] = [f.call("tests", exe, root, suite, seed) for seed in tests]
    shapes = {}
    probes = {}
    if high == f.TARGET:
        for name, root in roots.items():
            shapes[name] = f.call("shapes", exe, root, bench, challenge)
            with f.client("dates", exe, root, bench, challenge) as worker:
                probes[name] = {task: worker.ask("probe", task) for task in f.d.METHODS}
    return {
        "high": high,
        "test_seeds": tests,
        "challenge_seed": challenge,
        "metadata": metadata,
        "suites": paired,
        "probes": probes,
        "shapes": shapes,
        "sessions": records,
    }


def check_record(run):
    if "failure" in run:
        if not run["failure"]:
            raise ValueError("Invalid suite failure")
        return {"setup": run["failure"]}
    if not run["seen"] or set(run["seen"]) != set(run["sources"]) or run["exit"] not in (0, 1):
        raise ValueError("Unexpected test run")
    counts = Counter()
    for label, error in run["seen"].values():
        if label not in STATUS or not isinstance(error, str):
            raise ValueError("Invalid test status")
        counts[label] += 1
    if bool(run["exit"]) != bool(
        counts["error"] + counts["failure"] + counts["unexpected_success"]
    ):
        raise ValueError("Inconsistent suite exit code")
    return dict(counts)


def stability(repeats):
    if len(repeats) != 2:
        raise ValueError("Need both independent test sessions")
    records = [check_record(run) for run in repeats]
    names = set().union(*(run.get("seen", {}) for run in repeats))
    both = {}
    for name in names:
        pair = [
            run.get("seen", {}).get(name, ["setup" if "failure" in run else "missing", ""])[0]
            for run in repeats
        ]
        both[name] = pair[0] if pair[0] == pair[1] else "unstable"
    return records, both


def protect(paired, changed):
    first, original = stability(paired["new"])
    witnesses = {k for k, v in original.items() if v == "ok"}
    if not witnesses:
        raise ValueError("No reproducible reference tests")
    paths = [run["sources"] for run in paired["new"]]
    if any(paths[0][k] != paths[1][k] for k in witnesses):
        raise ValueError("Current test sources changed during the study")
    sources = paths[0]
    modified = {k for k in witnesses if sources[k] in changed}
    forms = {k for k in witnesses if k.startswith("forms_tests.")}
    output = {
        "earlier": first,
        "witnesses": len(witnesses),
        "stable_changed": len(modified),
        "no_source": sum(not sources[k] for k in witnesses),
        "unstable": sum(v == "unstable" for v in original.values()),
        "forms": len(forms),
        "models": sum(k.startswith("model_fields.") for k in witnesses),
        "outcomes": {},
    }
    for name, runs in paired.items():
        series, status = stability(runs)
        missing = "setup" if any("failure" in run for run in runs) else "missing"
        problems = {
            k: status.get(k, missing) for k in sorted(witnesses) if status.get(k, missing) != "ok"
        }
        affected = {sources[k].split("::", 1)[0] for k in problems if sources[k]}
        output["outcomes"][name] = {
            "repeats": series,
            "lost": len(problems),
            "modules": sorted(affected),
            "by_type": dict(Counter(problems.values())),
            "lost_changed": len(problems.keys() & modified),
            "lost_forms": len(problems.keys() & forms),
            "ids": problems,
        }
    return output


def challenge(unit):
    results = {}
    shape = unit["shapes"]["new"]
    if len(shape) != 14 or any("error" in v for v in shape.values()):
        raise ValueError("Do not treat an unsupported feature as a valid reference")
    original = unit["probes"]["new"]
    for key in ROLES:
        current = unit["shapes"][key]
        changed = sorted(name for name in shape if shape[name] != current.get(name))
        summary = dj.guard({"outputs": {"new": original, "old": unit["probes"][key]}})
        results[key] = {
            "shape_changes": changed,
            "probes": summary,
            "clean": not changed and summary["compatible"],
        }
    return results


def sample(token, order, results):
    timings, hashes = {}, {}
    for tag, response in zip(order, results, strict=True):
        m = ROLES.index(tag)
        if isinstance(response, dict):
            if set(response) != {"error"} or not response["error"]:
                raise ValueError("Unrecognized worker failure")
            timings[m] = hashes[m] = None
        else:
            duration, sig = response
            if not dj.is_digest(sig):
                raise ValueError("Invalid date output")
            timings[m], hashes[m] = duration, sig
    valid = {m: v is not None and v == hashes[0] for m, v in hashes.items()}
    return matched.Sample(token, tuple(timings), timings, valid)


def decisions(plan, actual, contract, guard, extra):
    if actual[:2] != plan[:2]:
        raise ValueError("Wrong hash seed or initialization order")
    steps = {}
    separate = {}
    for index, (expected, pair) in enumerate(zip(plan[2], actual[2], strict=True)):
        command, measurements = pair
        if command != expected:
            raise ValueError("Unexpected timing command")
        phase, years, order = command
        observation = sample(index, order, measurements)
        steps.setdefault(phase, []).append(observation)
        if phase == "years":
            separate.setdefault(str(years), []).append(observation)
    proposal = matched.choose(steps["decision"], contract, compose=True)
    name = ROLES[proposal["confirmed"]] if proposal["confirmed"] else None
    lost = bool(name and guard[name]["lost"])
    keep = name if not lost else None

    def scores(rows):
        return {ROLES[k]: v for k, v in matched.score(rows, contract, FAMILY).items()}

    return {
        **proposal,
        "timing_choice": name,
        "veto": lost,
        "retained": keep,
        "additional_loss": bool(keep and not extra[keep]["clean"]),
        "pilot": scores(steps["decision"][:3]),
        "audit": scores(steps["decision"][3:]),
        "held": scores(steps["same"]),
        "shifted": scores(steps["years"]),
        "years": {k: scores(z) for k, z in separate.items()},
    }


def analyze(doc, prior):
    if doc["version"] != revision() or doc["source"] != prior or len(doc["cases"]) != len(PANELS):
        raise ValueError("Study code or historical inputs changed")
    tests, more, experiments = schedule()
    result = {"count": prior["count"], "limit_ns": prior["limit_ns"]}
    probe = matched.Program(prior["limit_ns"] * prior["count"])
    for hi, record in zip(PANELS, doc["cases"], strict=True):
        if (
            record["high"] != hi
            or record["test_seeds"] != tests
            or record["challenge_seed"] != more
        ):
            raise ValueError("Unexpected case or seeds")
        roles = set(ROLES if hi == f.TARGET else ["new", "old"])
        if set(record["suites"]) != roles:
            raise ValueError("Missing historical package or experiment")
        guard = protect(record["suites"], set(record["metadata"]["changed"]))
        output = {"tests": guard}
        if hi == f.TARGET:
            harder = challenge(record)
            output.update(
                challenge=harder,
                sessions=[
                    decisions(a, b, probe, guard["outcomes"], harder)
                    for a, b in zip(experiments, record["sessions"], strict=True)
                ],
            )
        elif record["sessions"] or record["shapes"] or record["probes"]:
            raise ValueError("Cannot use a non-selected witness set for nomination")
        result[str(hi)] = output
    return result


def collect(folder, env, dest, history, resume):
    exe, env = f.db.environment(env)
    if env != history["environment"]:
        raise ValueError("Pair the trial with its original environment")
    cases = []
    start = time.monotonic()
    with TemporaryDirectory() as directory:
        bench = Path(directory)
        if f.d.unpack(folder, bench) != history["benchmark"]:
            raise ValueError("The sealed benchmark has changed")
        for hi in PANELS:
            cached = dest / "progress" / f"{hi}.json.gz"
            if cached.exists():
                record = dj.read(cached)
                if not resume or record["version"] != revision():
                    raise ValueError("Use an empty output directory")
                outcome = record["data"]
            else:
                with f.work(folder, hi) as (suite, roots, meta):
                    outcome = run_interval(exe, roots, meta, suite, bench, hi, history["count"])
                cached.parent.mkdir(exist_ok=True, parents=True)
                dj.save(cached, {"version": revision(), "data": outcome})
            cases.append(outcome)
            print("Interval", hi, round(time.monotonic() - start, 2), flush=True)
    return {"source": history, "version": revision(), "cases": cases}


def explain(result):
    for high in PANELS:
        row = result[str(high)]
        tests = row["tests"]
        print("Interval", high, "witnesses", tests["witnesses"], "changed", tests["stable_changed"])
        for k, t in tests["outcomes"].items():
            print(k, t["lost"], t["by_type"], "changed", t["lost_changed"])
        for r in row.get("sessions", []):
            print("Decision", r["timing_choice"], r["retained"], "challenge", r["additional_loss"])
            for key in ("held", "shifted"):
                print(key, "hits / 20", {k: r[key][k]["hits"] for k in ROLES[1:]})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data/django"))
    cli.add_argument("--env", type=Path, default=Path("runs/django-env"))
    cli.add_argument("--django", type=Path, default=Path("results/django"))
    cli.add_argument("--out", type=Path, default=Path("runs/forms"))
    multi = cli.add_mutually_exclusive_group()
    for arg in ("verify", "verify-source", "preflight", "resume"):
        multi.add_argument("--" + arg, action="store_true")
    args = cli.parse_args()
    ledger = args.out / "forms.json.gz"
    summary = args.out / "forms.json"
    prior = prerequisites(args.django)
    if not args.verify:
        f.d.prepare(args.data)
    if args.preflight:
        f.preflight(args.data, f.db.environment(args.env)[0])
        return
    if args.verify or args.verify_source:
        doc = dj.read(ledger)
        if args.verify_source:
            for hi, row in zip(PANELS, doc["cases"], strict=True):
                with f.work(args.data, hi) as (_, _, metadata):
                    if row["metadata"] != metadata:
                        raise ValueError("Edited source or test selection changed")
        result = analyze(doc, prior)
        if json.loads(summary.read_text()) != result:
            raise ValueError("Results differ from original")
    else:
        if ledger.exists() or summary.exists():
            raise FileExistsError("Choose a fresh output directory")
        doc = collect(args.data, args.env, args.out, prior, args.resume)
        result = analyze(doc, prior)
        dj.save(ledger, doc)
        summary.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    explain(result)


if __name__ == "__main__":
    main()
