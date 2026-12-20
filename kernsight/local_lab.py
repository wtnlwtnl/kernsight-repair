"""Local experiments and replay, shared by the research CLI and the standalone ZIP."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def register(commands, *, bundled=False):
    from .experiment import REVERSALS

    p = commands.add_parser("lab", help="try a conditional repair on disposable SQLite snapshots")
    p.add_argument("--seed", type=int, default=4409)
    p.add_argument(
        "--detector",
        choices=("two", "three", "rank", "paired", *REVERSALS),
        default="two",
        help="Choose paired reversals (serial), ranges (serial-range), or a protected radius (serial-priority)",
    )
    signed = p.add_mutually_exclusive_group()
    signed.add_argument(
        "--immediate",
        action="store_true",
        help="Stop at the informative crossing with adjusted confirmation (serial modes only)",
    )
    signed.add_argument(
        "--skip-idle",
        action="store_true",
        help="Also scan informative pairs under conditional sign balance (serial modes only)",
    )
    p.add_argument(
        "--priority-bp",
        type=int,
        help="Set one preferred radius before any timing (1..2000, serial-priority only)",
    )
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
    clients = [p, replay]
    if bundled:
        sample = commands.add_parser("sample", help="Inspect a bundled record")
        sample_set = sample.add_mutually_exclusive_group()
        sample_set.add_argument("--ordered", action="store_true", help="Use the ordered record")
        sample_set.add_argument(
            "--serial", action="store_true", help="Use the reversal trial that abstained"
        )
        sample.set_defaults(pairing=False)
        clients.append(sample)
    for sub in clients:
        sub.add_argument(
            "--opposite",
            action="store_true",
            help="Serial modes at radius zero. Require a majority on the unobserved orders",
        )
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


def execute(args, parser):
    from . import experiment

    try:
        if args.task == "lab":
            from . import index_demo

            stages = index_demo.STAGES
        else:
            if args.task == "sample":
                from importlib.resources import files

                name = (
                    "serial.json"
                    if args.serial
                    else "ordered.json"
                    if args.ordered
                    else "receipt.json"
                )
                source = files("kernsight").joinpath(name)
            else:
                source = args.source
            data = json.loads(source.read_text(encoding="utf-8"))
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
                detector=args.detector,
                priority_bp=args.priority_bp,
                skip_idle=args.skip_idle,
                immediate_release=args.immediate,
                opposite=args.opposite,
                radius_bp=args.radius_bp,
            )
            if args.save:
                args.save.parent.mkdir(exist_ok=True, parents=True)
                with args.save.open("x", encoding="utf-8") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)
                    f.write("\n")
        elif args.pairing:
            if args.opposite:
                raise ValueError("Cannot combine pairing diagnostics and reversal claims")
            from . import pairing

            summary = pairing.receipt(data, goals, radius_bp=args.radius_bp, explain=args.explain)
            print(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))
            return
        else:
            chosen = experiment.recommend(
                data, goals, radius_bp=args.radius_bp, opposite=args.opposite
            )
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
        if "monitoring" in data:
            summary["monitoring_executions"] = data["monitoring"]
            if "pilot" in data:
                summary["required_votes"] = data["pilot"]["votes"]
                summary["confirmation_requests"] = data["pilot"]["requests"]
        if "detector" in data:
            summary["detector"] = data["detector"]
        if data.get("skip_idle") or data.get("immediate_release"):
            option = "skip_idle" if data.get("skip_idle") else "immediate_release"
            summary[option] = True
            summary["signed_alarm"] = data["alarm"]["signed"] if data["alarm"] else None
        if "priority_bp" in data:
            summary["priority_bp"] = data["priority_bp"]
        if data.get("sequence"):
            summary["job_only_fallback"] = data["sequence"]["job_only_fallback"]
            summary["covered_stage_sets"] = data["sequence"]["covered"]
        if data["schema"] == experiment.SERIAL_VERSION:
            summary["require_unobserved"] = args.opposite
            summary["confirmation"] = data.get("reversal")
        if args.explain:
            from . import explain

            summary["explanation"] = (
                explain.receipt(data, goals, radius_bp=args.radius_bp)
                if summary["suggested_edits"]
                else None
            )
        print(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    return


def main(argv=None, *, bundled=False):
    parser = argparse.ArgumentParser(
        prog="kernsight-lab",
        description="Time reversible SQLite changes or inspect a saved record.",
    )
    register(parser.add_subparsers(dest="task", required=True), bundled=bundled)
    execute(parser.parse_args(argv), parser)


if __name__ == "__main__":
    main()
