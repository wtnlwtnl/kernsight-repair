"""CLI for reproducible CPU runs."""

from __future__ import annotations

import argparse
from pathlib import Path

from threadpoolctl import threadpool_limits


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kernsight")
    commands = parser.add_subparsers(dest="task", required=True)
    for task in ("amtrace", "rcaeval"):
        p = commands.add_parser(task)
        p.add_argument("--data", type=Path, default=Path("data") / task)
        p.add_argument("--out", type=Path, default=Path("runs") / task)
        p.add_argument("--threads", type=int, default=2)
        p.add_argument("--save-models", action="store_true")
        if task == "amtrace":
            p.add_argument(
                "--legacy",
                type=Path,
                help="Optional runtime/models with finished first-stage outputs",
            )
    args = parser.parse_args(argv)
    if args.threads < 1:
        parser.error("Expected at least one CPU thread")
    from . import amtrace, rcaeval

    with threadpool_limits(limits=args.threads):
        if args.task == "amtrace":
            amtrace.run(args.data, args.out, args.legacy, args.save_models)
        elif args.task == "rcaeval":
            rcaeval.run(args.data, args.out, args.save_models)


if __name__ == "__main__":
    main()
