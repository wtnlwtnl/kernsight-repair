# A second repair that keeps the span joins

21 December 2026 UTC, before compiling any of the [first repair
candidates](PLAN.md) or the patch below. The 24 combinations and
parent-only costs in #165760 are partially known. Under normal linking,
allowing replacement restores the symbol requirement at 0.2%. None of the
24 choices meets all four functional checks and all five cost caps at
1% or below. The path workload is a bottleneck.

## Why try a different part of the parser?

Inspection of `parse_path_segment_with_path_span` and a development
profile of the eight-component program on the parent plus #165569
suggest adjacent work on the same path. On a plain separator the parser
can examine the next token in two different places. The first checks for
generic arguments after `::`. The second checks for an import like
`a::{b}`. Each lookahead can also inspect the same token for a third
colon during error recovery. The four related out-of-line symbols in
that single development profile accounted for roughly 4.58 million out
of 79.90 million instructions. These self counts include overhead besides
looking up a token. No particular saving follows from this value.

[Peek](peek.patch) asks for the following token kind once and handles a
recoverable third colon, preserving the check that records an expected
separator. It forwards the import result from a segment with no arguments
only when it actually checked the separator. Checking trailing angle
brackets leaves the cursor unchanged in that branch. After consuming
arguments or recovering from trailing brackets it examines the current
position again. Module paths still perform the import test when needed.
No span or token is skipped. The optimization changes work adjacent to
the regression and can save cost even on versions without it. It does
not establish that lookahead was the original cause.

## What will count as success?

Keep the original four builds, all original checks, and the 25 workloads
per version. Also run them on these two separately named versions.

* Peek applies the patch to the complete rollup.
* Both applies the same patch to the R-111 tree, replacing A with the
  subsequent alternative and retaining B, C and D. There is no span
  shortcut in either additional version.

The primary question for this extension is whether Both, using executable
output for the two Hello programs, meets **all** four functional checks
and the five target caps at **0.2%** relative to the original source-built
parent. Use the three-run medians, then the extreme range comparison,
and report all original caps of 0.1, 0.2, 0.5 and 1%. Any failure rules
out success under that policy. Also give each version's minimum common
tolerance for these five costs even if a functional witness is lost.
Report the object mode separately. Use the original parent measurements
from the factorial study. Neither new state changes that original menu.
Changes across fresh builds can differ for other reasons, including layout.

## Additional checks for all six builds

* Check three spellings under each of two Windows targets as in the original
  source experiment. Repeat the two native Hello inputs with normal
  linking as in [the sensitivity analysis](../factorial/LINK.md).
* Compare printed, unexpanded syntax trees and diagnostics using
  `-Zunpretty=ast-tree`, edition 2021 and JSON errors. Take every regular
  `.rs` file containing the byte sequence `::` and no more than 100 KiB
  under the Rust `tests/ui` directories `parser`, `macros`, `resolve` and
  `imports`. There are 856 such files. One larger file of 8,121,886 bytes
  is excluded. Preserve digests, process status and crashes. Smoke testing
  the invocation on four files of another baseline checked repeatability.
  A matching parse error is a matched observation only. Report it
  separately from a successful invocation. The input suites may overlap
  with the 101 previous diagnostics. Do not add them as distinct tests.
* Use all six pinned crates from [the earlier case](../case/README.md),
  including their exact editions and library paths, without Cargo features,
  build scripts or dependent crates. Run the same three fresh metadata
  compilations per input with a single front-end thread and Cachegrind.
  Report both directions and adverse changes over 0.2% versus Whole.
  Each of these compilations includes more than parsing. A library metadata
  build does not measure a linked application.
* For the two extra builds repeat the original generated inputs, 18
  standalone files, 101 diagnostics, emitted bytes and B/C/D checks. The
  direct span-library comparison applies only to Ordered. Report results
  even when the simple inline baseline is better, an output differs, a
  cost grows or a declared cap fails. No claim of a generally safe
  compiler patch follows from these probes.
