"""Replay the optional bit-vector check with two independent SMT solvers."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECKS = {
    "reachable": "sat",
    "underflow": "unsat",
    "skips_slow": "unsat",
    "different": "unsat",
    "mutant_no_enclosure": "sat",
    "mutant_no_order": "sat",
    "mutant_no_root": "sat",
    "mutant_truncation": "sat",
}


def cvc5_results(program):
    import cvc5

    solver = cvc5.Solver()
    solver.setOption("incremental", "true")
    parser = cvc5.InputParser(solver)
    parser.setStringInput(cvc5.InputLanguage.SMT_LIB_2_6, program, "guard.smt2")
    results = []
    while not parser.done():
        cmd = parser.nextCommand()
        if not cmd.isNull():
            results += cmd.invoke(solver, parser.getSymbolManager()).split()
    return cvc5.__version__, results


def z3_results(program):
    import z3

    ctx = z3.Context()
    result = z3.Z3_eval_smtlib2_string(ctx.ref(), program)
    return z3.get_full_version(), result.split()


def run():
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    targets = {
        "ordered.patch": manifest["builds"]["ordered"]["patch"],
        "guard.smt2": manifest["guard"],
    }
    for name, digest in targets.items():
        if hashlib.sha256((HERE / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Content has changed for " + name)
    program = (HERE / "guard.smt2").read_text()
    for solver, fn in (("z3", z3_results), ("cvc5", cvc5_results)):
        version, results = fn(program)
        if results != list(CHECKS.values()):
            raise ValueError(f"Unexpected solver response for {solver} {version}: {results}")
        for key, result in zip(CHECKS, results, strict=True):
            print(solver, version, key, result)


if __name__ == "__main__":
    run()
