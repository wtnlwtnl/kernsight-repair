"""Commands for the research branch of KernSight."""

from __future__ import annotations

import argparse
from pathlib import Path

from threadpoolctl import threadpool_limits


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kernsight", description=__doc__)
    commands = parser.add_subparsers(dest="task", required=True)
    p = commands.add_parser(
        "diagnose", help="review a timestamped file without changing the system"
    )
    p.add_argument("--csv", type=Path, required=True)
    p.add_argument("--profile", choices=["generic", "amtrace", "services"], default="generic")
    p.add_argument(
        "--trusted-model",
        type=Path,
        help="Pickles can execute code. Supply only your own locally trained output.",
    )
    p.add_argument("--method", choices=["relative", "relative-one", "envelope"], default="relative")
    p.add_argument("--fields", help="Explicit comma-separated raw columns for generic mode")
    p.add_argument("--step", type=float, default=1.0)
    p.add_argument("--warm", type=int, default=36)
    p.add_argument(
        "--all-alarms",
        action="store_true",
        help="For one AMTrace host, report the whole notification sequence",
    )
    p.add_argument("--threshold", type=float, default=3.0)
    p.add_argument("--out", type=Path)
    p.add_argument("--threads", type=int, default=2)
    p = commands.add_parser(
        "verify", help="review externally measured paired timings, with an optional audit"
    )
    p.add_argument("--csv", type=Path, required=True)
    p.add_argument(
        "--limit-ms",
        type=float,
        required=True,
        help="Predeclared healthy median latency in milliseconds",
    )
    p.add_argument("--out", type=Path)
    p = commands.add_parser(
        "scope", help="review two candidate restorations on matched four-arm trials"
    )
    p.add_argument("--csv", type=Path, required=True)
    p.add_argument(
        "--limits-ms",
        type=float,
        nargs=2,
        required=True,
        metavar=("FIRST", "SECOND"),
        help="Two fixed upper bounds in ms, specify before measurement",
    )
    p.add_argument("--job-only", action="store_true", help="Use only the sum of the bounds")
    p.add_argument("--checks", type=Path, help="Additional functional checks after confirmation")
    p.add_argument("--out", type=Path)
    from .templates import TEMPLATES

    p = commands.add_parser("preview", help="render an inert, version-checked historical patch")
    p.add_argument("template", choices=tuple(TEMPLATES))
    p.add_argument("--source", type=Path, required=True, help="Root of the source checkout")
    p = commands.add_parser("deadlines", help="check a repair for each subset of stage deadlines")
    p.add_argument("--history", type=Path, required=True)
    p.add_argument("--slots", type=int, choices=(2, 3), default=3)
    p.add_argument("--blocks", type=Path, help="Complete pilot and confirmation requests so far")
    p.add_argument("--pin", help="Require the same history through the first alarm")
    p.add_argument(
        "--checks", type=Path, help="Same functional checks on every requested alternative"
    )
    p.add_argument("--protect", default="all", help="all, none, or the protected stage letters")
    p.add_argument("--radius-bp", type=int, default=0, help="Common tolerance in basis points")
    p.add_argument(
        "--explain", action="store_true", help="Identify sufficient deadlines and minimal waivers"
    )
    p.add_argument("--roster", type=Path, help="Fixed CSV of distinct post-pilot request IDs")
    p.add_argument(
        "--draw", type=Path, help="Create once after the pilot or replay the saved roster draw"
    )
    p.add_argument(
        "--full-budget",
        action="store_true",
        help="For a fixed roster, fit as many complete requests as possible in 80 calls",
    )
    p = commands.add_parser("range", help="review an alarm and request the next matched executions")
    p.add_argument("--history", type=Path, required=True)
    p.add_argument("--slots", type=int, choices=(2, 3), default=3)
    p.add_argument("--job-only", action="store_true", help="Start without individual stage limits")
    p.add_argument(
        "--pin", help="Check the first reported plan_sha256 against this history and target"
    )
    p.add_argument("--blocks", type=Path, help="Accumulated complete blocks, pilot first")
    p.add_argument("--checks", type=Path, help="Functional checks on the confirmed candidate")
    p = commands.add_parser(
        "propose", help="preview an unverified Python restore from matched profiles"
    )
    p.add_argument(
        "--loop-cache",
        action="store_true",
        help="Instead preview a loop-local computation cache for manual purity review",
    )
    p.add_argument("--previous", type=Path, required=True)
    p.add_argument("--current", type=Path, required=True)
    p.add_argument("--before", type=Path, required=True, help="JSON profile from previous")
    p.add_argument("--after", type=Path, required=True, help="JSON profile from current")
    p = commands.add_parser("propagation", help="evaluate held-out types with completed spans")
    p.add_argument("--data", type=Path, default=Path("runs/propagation-input"))
    p.add_argument("--out", type=Path, default=Path("runs/propagation"))
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--save-models", action="store_true")
    p.add_argument("--resume", action="store_true")
    datasets = {
        "kubewatch": ("kubewatch", "calibrate from unlabelled histories on KubeWatch"),
        "bayes": ("rcaeval", "compare an online Bayesian detector and a rolling mean scan"),
        "native": (
            "KernSight-Robust/output",
            "evaluate a Clean or Robust 15-second output directory",
        ),
        "dejavu": ("dejavu", "evaluate chronological root-node monitoring on four DejaVu datasets"),
        "amtrace": ("amtrace", "train a causal-prefix onset and root classifier"),
        "rcaeval": ("rcaeval", "evaluate leave-one-system-out service localization"),
        "budget": ("amtrace", "enforce a per-host prefix cap on additional alarms"),
        "persistent": ("amtrace", "add a validation-budgeted alarm on sustained evidence"),
        "shift": ("rcaeval", "explore domain shift with and without target calibration"),
        "ablation": ("amtrace", "isolate the AMTrace history features"),
        "audit": ("amtrace", "rescore original alarms and reports with one credit per event"),
    }
    for task, (dataset, help_text) in datasets.items():
        p = commands.add_parser(task, help=help_text)
        p.add_argument("--data", type=Path, default=Path("data") / dataset)
        p.add_argument("--out", type=Path, default=Path("runs") / task)
        p.add_argument("--threads", type=int, default=2)
        if task in ("amtrace", "rcaeval", "shift", "persistent", "budget"):
            p.add_argument("--save-models", action="store_true")
        if task == "budget":
            p.add_argument(
                "--model",
                type=Path,
                default=Path("runs/persistent/persistent.joblib"),
                help="Only use your own trusted persistent --save-models output",
            )
        if task == "persistent":
            p.add_argument(
                "--onset-model",
                type=Path,
                default=Path("runs/amtrace/amtrace.joblib"),
                help="Use your own trusted output from amtrace --save-models. Pickles can execute code.",
            )
        if task == "amtrace":
            p.add_argument("--legacy", type=Path, help="runtime/models after the legacy detector")
        if task == "audit":
            p.add_argument("--legacy", type=Path, default=Path("runtime/models"))
            p.add_argument("--new-cases", type=Path)
    p = commands.add_parser("nezha", help="test RCAEval transfer on subsequent days of Nezha")
    p.add_argument("--data", type=Path, default=Path("data/nezha"))
    p.add_argument("--out", type=Path, default=Path("runs/nezha"))
    p.add_argument("--threads", type=int, default=2)
    p.add_argument(
        "--models",
        type=Path,
        default=Path("runs/shift"),
        help="Only trusted local output from shift --save-models. Pickles can execute code.",
    )
    p = commands.add_parser(
        "traces", help="diagnose Nezha at known incident times with call residuals"
    )
    p.add_argument("--data", type=Path, default=Path("data/nezha"))
    p.add_argument("--calls", type=Path, default=Path("data/nezha-traces"))
    p.add_argument("--out", type=Path, default=Path("runs/traces"))
    p = commands.add_parser(
        "demo", help="exercise detection, diagnosis, reversible local repair and audit"
    )
    p.add_argument("--out", type=Path, default=Path("runs/demo"))
    p.add_argument("--seed", type=int, default=7331)
    p.add_argument("--case", choices=("all", "single", "double", "audit", "volume"), default="all")
    p = commands.add_parser("lab", help="try a conditional repair on disposable SQLite snapshots")
    p.add_argument("--seed", type=int, default=4409)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--prune", action="store_true", help="Skip settled comparisons")
    mode.add_argument(
        "--ordered",
        action="store_true",
        help="Keep partial answers in a fixed pilot order on a dense schedule",
    )
    p.add_argument("--save", type=Path, help="Save a new, replayable JSON receipt")
    replay = commands.add_parser(
        "receipt", help="Check a saved experiment without executing any workload"
    )
    replay.add_argument("source", type=Path)
    replay.add_argument(
        "--pairing",
        action="store_true",
        help="Require all confirmation matchings of an unpruned receipt",
    )
    for sub in (p, replay):
        sub.add_argument(
            "--explain",
            action="store_true",
            help="Identify sufficient deadlines and minimal waivers",
        )
        sub.add_argument(
            "--protect",
            nargs="+",
            default=["all"],
            metavar="STAGE",
            help="all (default), none, or space-separated names",
        )
        sub.add_argument(
            "--radius-bp", type=int, default=0, help="Radius in basis points (0..2000)"
        )
    p = commands.add_parser("repair", help="run reversible local interventions and controls")
    p.add_argument("--out", type=Path, default=Path("runs/repair"))
    p.add_argument("--repeats", type=int, default=1, help="repetitions per scenario")
    p.add_argument("--seed", type=int, default=50281)
    p.add_argument("--scenario", help="one workload, e.g. catalog.key or traffic-burst")
    args = parser.parse_args(argv)
    if args.task in ("lab", "receipt"):
        import json

        from . import experiment

        try:
            if args.task == "lab":
                from . import index_demo

                stages = index_demo.STAGES
            else:
                data = json.loads(args.source.read_text(encoding="utf-8"))
                if not isinstance(data, dict) or not isinstance(data.get("stages"), list):
                    raise ValueError("Expected a named experiment receipt")
                stages = data["stages"]
            goals = (
                stages
                if args.protect == ["all"]
                else ([] if args.protect == ["none"] else args.protect)
            )
            if args.task == "lab":
                if (
                    len(set(goals)) != len(goals)
                    or set(goals) - set(stages)
                    or not 0 <= args.radius_bp <= 2000
                ):
                    raise ValueError("Unknown or repeated stage or radius outside 0..2000")
                if args.save and args.save.exists():
                    raise ValueError("Save into a new file")
                data, summary = index_demo.demo(
                    seed=args.seed,
                    goals=goals,
                    prune=args.prune,
                    ordered=args.ordered,
                    radius_bp=args.radius_bp,
                )
                if args.save:
                    args.save.parent.mkdir(exist_ok=True, parents=True)
                    with args.save.open("x", encoding="utf-8") as f:
                        json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)
                        f.write("\n")
            elif args.pairing:
                from . import pairing

                summary = pairing.receipt(
                    data, goals, radius_bp=args.radius_bp, explain=args.explain
                )
                print(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))
                return
            else:
                chosen = experiment.recommend(data, goals, radius_bp=args.radius_bp)
                summary = {
                    "status": data["status"],
                    "decision_executions": data["observed"],
                    "scope": data["scope"],
                    "protected": goals,
                    "radius_bp": args.radius_bp,
                    "suggested_edits": list(chosen or ()),
                    "replayed": True,
                    "executed": False,
                }
            if data.get("sequence"):
                summary["job_only_fallback"] = data["sequence"]["job_only_fallback"]
                summary["covered_stage_sets"] = data["sequence"]["covered"]
            if args.explain:
                from . import explain

                summary["explanation"] = explain.receipt(data, goals, radius_bp=args.radius_bp)
            print(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))
        except (OSError, ValueError, TypeError) as exc:
            parser.error(str(exc))
        return
    if args.task in ("preview", "range", "deadlines"):
        import csv
        import json

        from . import inspection, templates

        try:
            if args.task == "preview":
                report = templates.preview(args.source, args.template)
            elif args.task == "deadlines":
                from . import deadline_review

                report = deadline_review.review(
                    args.history,
                    roster=args.roster,
                    draw=args.draw,
                    full_budget=args.full_budget,
                    d=args.slots,
                    blocks=args.blocks,
                    checks=args.checks,
                    pin=args.pin,
                    protect=args.protect,
                    explain=args.explain,
                    radius_bp=args.radius_bp,
                )
            else:
                report = inspection.review(
                    args.history,
                    d=args.slots,
                    local=not args.job_only,
                    blocks=args.blocks,
                    checks=args.checks,
                    pin=args.pin,
                )
            print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
        except (csv.Error, ValueError, OSError, OverflowError, SyntaxError) as err:
            parser.error(str(err))
        return
    if args.task == "scope":
        import csv

        from .operate import emit
        from .scope import review

        try:
            if args.out and (args.out.is_symlink() or args.out.exists()):
                raise FileExistsError("Choose a fresh output path")
            emit(
                review(
                    args.csv,
                    tuple(k * 1e6 for k in args.limits_ms),
                    local=not args.job_only,
                    checks=args.checks,
                ),
                args.out,
            )
        except (csv.Error, ValueError, OSError, OverflowError) as error:
            parser.error(str(error))
        return
    if args.task == "propose":
        from .operate import emit
        from .profiles import preview

        try:
            emit(
                preview(
                    args.previous, args.current, args.before, args.after, loop_cache=args.loop_cache
                ),
                None,
            )
        except (KeyError, ValueError, TypeError, OSError, OverflowError, SyntaxError) as error:
            parser.error(str(error))
        return
    if args.task == "diagnose" and args.all_alarms and args.profile != "amtrace":
        parser.error("--all-alarms currently requires --profile amtrace")
    if args.task in ("diagnose", "verify"):
        from . import operate

        if getattr(args, "threads", 1) < 1:
            parser.error("Expected a positive thread limit")
        with threadpool_limits(limits=getattr(args, "threads", 1)):
            try:
                result = (
                    operate.diagnose(args)
                    if args.task == "diagnose"
                    else operate.review(args.csv, args.limit_ms * 1e6)
                )
                operate.emit(result, args.out)
            except (ValueError, KeyError, FileNotFoundError) as err:
                parser.error(str(err))
        return
    if args.task == "traces":
        from . import traces

        traces.run(args.data, args.calls, args.out)
        return
    if args.task == "demo":
        from . import demo

        demo.run(args.out, args.case, args.seed)
        return
    if args.task == "repair":
        from . import replay

        chosen = [s for s in replay.SCENARIOS if args.scenario in (None, s.name)]
        if not chosen or args.repeats < 1:
            parser.error("Requires a valid workload name and at least one repetition")
        replay.run(args.out, args.repeats, args.seed, chosen)
        return
    if args.threads < 1:
        parser.error("Expected at least one CPU thread")
    from . import ablation, amtrace, audit, bayes, dejavu, native, nezha, persistent, rcaeval, shift

    with threadpool_limits(limits=args.threads):
        if args.task == "amtrace":
            amtrace.run(args.data, args.out, args.legacy, args.save_models)
        elif args.task == "budget":
            from . import budget

            budget.run(args.data, args.out, args.model, args.save_models)
        elif args.task == "persistent":
            persistent.run(args.data, args.out, args.onset_model, args.save_models)
        elif args.task == "audit":
            audit.run(args.data, args.legacy, args.out, args.new_cases)
        elif args.task == "ablation":
            ablation.run(args.data, args.out)
        elif args.task == "rcaeval":
            rcaeval.run(args.data, args.out, args.save_models)
        elif args.task == "propagation":
            from . import propagation_study

            propagation_study.run(args.data, args.out, args.save_models, args.resume)
        elif args.task == "kubewatch":
            from . import kubewatch

            kubewatch.run(args.data, args.out)
        elif args.task == "bayes":
            bayes.run(args.data, args.out)
        elif args.task == "native":
            native.run(args.data, args.out)
        elif args.task == "dejavu":
            dejavu.run(args.data, args.out)
        elif args.task == "nezha":
            nezha.run(args.data, args.out, args.models)
        elif args.task == "shift":
            shift.run(args.data, args.out, args.save_models)


if __name__ == "__main__":
    main()
