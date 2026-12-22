"""Independent finite checks for the symbol experiment and the transfer decision rule."""

from __future__ import annotations

import itertools as it
import unittest

from decisions import Cost
from fusion_cases import parse
from fusion_results import ROOT, counter_check, fixed_library, read, verify_inputs
from fusion_transfer import OUTCOMES, ROLES, linking, score
from fusion_workloads import classify
from transfer_inputs import extension, schedule, selected


def point(v):
    return Cost(v, v, v)


def truth(p, w, j, f, threshold):
    whole, joint, fuse = (v * 10000 <= p * (10000 + threshold) for v in (w, j, f))
    return dict(
        w_pass=whole,
        j_pass=joint,
        f_pass=fuse,
        recovered=not joint and fuse,
        lost=joint and not fuse,
        saved=(j - f) * 10000 >= threshold * j,
        added=(f - j) * 10000 >= threshold * j,
    )


class Fusion(unittest.TestCase):
    def test_fixed(self):
        verify_inputs()
        a, b = selected(), extension()
        self.assertEqual([len(a), len(b), len(a | b)], [31, 27, 58])
        self.assertEqual(sum(r["scenario"].startswith("incr-patched") for r in b.values()), 5)
        self.assertEqual(sorted(schedule("fuse", a | b)), sorted(a | b))

    def test_untimed_checks(self):
        off = parse("Rlib No 12 0 12 0 5 0 1")
        both = parse("Executable No 56 56 56 5 6 11 3")
        row = dict(phase="final", stderr="0" * 64, status=0, records=[off, both])
        result = classify(row)
        self.assertEqual((result["kind"], result["lists"], result["shared"]), ("reuse", 4, 5))
        self.assertEqual(classify(dict(row, records=[off]))["kind"], "no_reuse")
        self.assertEqual(classify(dict(row, records=[]))["kind"], "not_called")
        self.assertEqual(classify(dict(row, status=1))["lists"], "")
        self.assertEqual(
            classify(dict(phase="incomplete", failure="TimeoutExpired"))["kind"], "incomplete"
        )
        with self.assertRaises(ValueError):
            classify(dict(row, records=[dict(both, after=112)]))

    def test_compiler_changes_but_common_library(self):
        whole = read(ROOT / "repair/observations/whole.json")["binaries"]
        joint = read(ROOT / "repair/liveness/candidates/joint.json")["binaries"]
        self.assertNotEqual(whole["sysroot"], joint["sysroot"])
        fixed_library(whole)
        fixed_library(joint)
        with self.assertRaises(ValueError):
            fixed_library(dict(joint, sysroot=whole["sysroot"]))
        with self.assertRaises(ValueError):
            fixed_library(read(ROOT / "factorial/observations/parent-0.json")["binaries"])

    def test_range(self):
        options = [
            point(10000),
            point(10020),
            point(10021),
            Cost(9999, 10000, 10020),
            Cost(10020, 10021, 10043),
        ]
        for counts in it.product(options, repeat=4):
            versions = dict(zip(ROLES, counts, strict=True))
            outcomes = [truth(*obs, 20) for obs in it.product(*counts)]
            self.assertEqual(
                score(versions, 20, "range"), {k: all(q[k] for q in outcomes) for k in OUTCOMES}
            )
            self.assertEqual(score(versions, 20, "median"), truth(*(v.mid for v in counts), 20))

    def test_output_type(self):
        r = {"tool": "rustc", "argv": ["--crate-type", "bin", "--emit=dep-info,metadata,link"]}
        self.assertTrue(linking(r))
        self.assertFalse(linking(dict(r, tool="rustdoc")))
        for args in (
            ["--crate-type", "bin", "--emit=dep-info,metadata"],
            ["--crate-type", "lib", "--emit=link"],
        ):
            self.assertFalse(linking(dict(r, argv=args)))

    def test_visits(self):
        for line in (
            "Executable No 7 7 7 3 4 5 1",
            "ProcMacro No 0 8 8 0 2 5 0",
            "StaticLib ThinLocal 7 0 7 0 4 0 0",
            "Cdylib Fat 7 0 7 0 5 0 2",
        ):
            counter_check(parse(line))
        for line in (
            "Executable No 7 7 14 0 4 5 1",
            "Executable Unknown 7 7 7 3 4 5 1",
            "Unknown No 7 7 7 3 4 5 1",
            "ProcMacro No 8 8 8 0 4 5 1",
            "StaticLib ThinLocal 7 0 7 0 4 2 0",
            "Cdylib Fat 7 0 7 0 4 0 5",
        ):
            with self.assertRaises(ValueError):
                counter_check(parse(line))

    def test_filter_and_name_reuse(self):
        # Truth table for one visit. Aliases are export-only and are appended after the entry.
        # Sequence equality is checked in the actual ordered Rust lists in the checked build.
        for flags in it.product((False, True), repeat=8):
            ordinary, links, level, builtins, used, internal, decorated, alias = flags
            display = "fn"
            linker = "_fn@8" if decorated else display
            stored = linker if linker != display else None
            export_list = [(display, stored)] + ([("alias", None)] if alias else [])
            visible = level and not builtins
            old_exports = export_list if ordinary and visible else []
            old_links = [linker] if links and (visible or used or internal) else []
            new_exports, new_links = [], []
            if ordinary or links:
                if ordinary and visible:
                    if links:
                        new_links.append(display if stored is None else stored)
                    new_exports.extend(export_list)
                elif links and (visible or used or internal):
                    new_links.append(linker)
            self.assertEqual((old_exports, old_links), (new_exports, new_links))
