"""Evaluate both finer PELT grids in the pinned BIPeC process."""

import json
import sys
from functools import partial
from inspect import signature
from pathlib import Path
from types import SimpleNamespace

PENALTIES = (10, 5)


def refine(module):
    """Only redirect the Pelt call in bipec.py. Keep ruptures itself unchanged."""
    constructor = module.rpt.Pelt
    if signature(constructor).parameters["jump"].default != 5:
        raise ValueError("Changed default PELT resolution")
    module.rpt = SimpleNamespace(Pelt=partial(constructor, jump=1))


def main():
    sys.path.append(str(Path(__file__).resolve().parent))
    import bipec_child

    engine = bipec_child.setup(Path(sys.argv[1]), Path(sys.argv[2]))
    refine(sys.modules["bipec"])
    for line in sys.stdin:
        data, positions = json.loads(line)
        answers = {}
        for pen in PENALTIES:
            engine.pen = pen
            answers[str(pen)] = bipec_child.singles(engine, data, positions)
        print(json.dumps(answers, allow_nan=False, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
