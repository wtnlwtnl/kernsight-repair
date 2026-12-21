"""Create one portable, offline decision explorer directly from the source observations."""

import argparse
import json
from pathlib import Path

from decision_audit import ROOT, SETS, menus, validate


def render(root=ROOT, events=tuple(SETS), audit=True):
    data = []
    for event in events:
        for m in menus(root, event):
            if audit:
                validate(m, root / SETS[event][0] / "results")
            # Object keys that look like numbers can change order in JavaScript.
            data.append({**m, "order": list(m["keys"])})
    bare = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("<", r"\u003c")
    template = Path(__file__).with_suffix(".html.in").read_text(encoding="utf-8")
    if template.count("__MENUS__") != 1:
        raise ValueError("Missing substitution point")
    return template.replace("__MENUS__", bare)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--event", type=int, nargs="+", choices=tuple(SETS), default=tuple(SETS))
    p.add_argument("--output", type=Path, default=ROOT / "interventions.html")
    args = p.parse_args()
    args.output.write_text(render(args.root, args.event), encoding="utf-8", newline="\n")
    print("Rendered", len(args.event), "source studies in", args.output)
