"""Direct performance comparisons for public, linked actions in the linked case narratives."""

from __future__ import annotations

import argparse
from pathlib import Path

from net import Cache
from perf import collect

# Each source is https://github.com/rust-lang/rust/pull/<pr>#issuecomment-<comment>.
ACTIONS = {
    "revert": (
        162523,
        5613203989,
        "a36d05efab632d1ddf902b6a5c33b6d5d3b64131",
        "315ecf4a939def16631c2b25c3782ad67fc22160",
    ),
    "restore": (
        163936,
        7499347993,
        "c4a68fcc7ee8a8672cf3417e4b061422e440f733",
        "0d885462f476c44cfe99dc52f7f32d10210c6d97",
    ),
    "try": (
        166248,
        7039709285,
        "ec65cd52bba13d491ff65c9d218b39753755c84a",
        "0a666e4aea703a8e0818ac892e742ed40e27042b",
    ),
    "abi_revert": (
        165856,
        6827696920,
        "b4fe65c19d1bb6e720c843086b785493c453028d",
        "29a5d066d98b58d948d285ba22390a5f849f5938",
    ),
    "abi_try": (
        165881,
        6836479873,
        "29a5d066d98b58d948d285ba22390a5f849f5938",
        "ff44e1dec9bdd86148fbb44c7a420e4a7c759411",
    ),
}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    args = p.parse_args()
    client = Cache(args.cache, pause=3.15)
    tasks = [(pr, pr, a, b) for pr, _, a, b in ACTIONS.values()]
    collect(client, tasks)
