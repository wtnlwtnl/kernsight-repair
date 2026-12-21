# Checking proposed changes with Rust's own test driver

Exploratory strengthening of the [repair checks](../PEEK.md) on
21 December 2026 UTC. We know the first five repair builds, including
the considerable changes in the eight-segment case. Both is running.
We have inspected the test layout, bootstrap and driver sources.
We have not yet built this driver or run these tests with it.
The earlier code and cost limits remain fixed.

Our file-level checks do not interpret Rust's test directives, build
auxiliary crates, compare expected diagnostics, or expand revisions.
Use the **unmodified** `src/tools/compiletest` from the pinned source of
#165760 on Linux with two of the [five snapshots](../transfer/PLAN.md).
Compare Whole to Joint, the full proposed edit. Use the same tests
from the merged source for each, even where another source revision
changes tests. No blessing, manual expected-file adjustments or skipping
after inspection of failures.

* Include `tests/ui/parser`, `resolve`, `imports`, `macros` and
  `lint/dead-code` recursively. These cover the cached-lookahead and
  field-read changes, including the new diagnostic cases. Exclude
  `parser/survive-peano-lesson-queue.rs`, the 8 MB stress input excluded
  from the earlier screen. Also include `attributes/show_spans_macros.rs`,
  `proc-macro/mixed-site-span.rs` and `feature-gates/feature-gate-move-trait.rs`.
  The latter three target edits in D or C. Allow the driver to decide
  which revisions to compile and which to ignore.
* Use UI mode, no execution of compiled test executables (`--run never`),
  matching host and target, one job per invocation and fresh build
  directories. Compilation can still involve procedural macros and
  auxiliary crates. No timing claims. Record every case and revision
  status, including ignores. Require matching test rosters and report
  any transitions to failure. This check can find diagnostic and
  compilation errors. It does not test execution of generated programs.
* If dependencies or the driver layout need adjustment, diagnose against
  the original compiler first and freeze a common command before
  comparing. Keep failures affecting both compilers separate from
  newly introduced ones. The reference may itself fail in this build
  environment. This is a selected portion of the UI suite with overlap
  with the differential probes. Do not sum these counts.
## Additional runtime check after observing a disabled-execution failure

21 December 2026 UTC. Whole has reported a failure on
`parser/encode-symbol-ice-12920.rs`. The test explicitly requires a panic
message. With `--run never` the compiler succeeded and the harness
could not find the required text. We did not change this option or
drop the row. Joint has not run. A scan of the selected sources found
20 files with a `run-fail` directive. We inspected all 20. They have
simple entry points that assert, panic or unconditionally reach
a failing macro. The list includes all such sources regardless of
the first run's outcome.

In **a separate pass** run only these exact, hash-checked files on the
two snapshots with `--run auto` on the Linux host. Compare driver
outcomes by test and revision across modes. The tests deliberately
fail at runtime. The harness verifies the required behavior. Report
all four counts per status separately. Do not replace results in the
original disabled-execution table. Do not claim run-pass coverage.
## Source-location control

21 December, before measuring Joint. An unmodified Whole run first
produced differences for `parser/misspelled-keywords/ref.rs` and
several ambiguous-import diagnostics. The first case printed
`library/core/src/option.rs` with source text instead of an external
location. A direct compiler reproduction on Whole changed that path to
`/rustc/FAKE_PREFIX/library/core/src/option.rs` by installing the
standard `lib/rustlib/src/rust` symlink. See the implementation in
`rustc_session/src/config.rs` (lookup of `real_rust_source_base_dir`),
`rustc_metadata/src/rmeta/decoder.rs` (real to virtual remapping) and
`src/tools/compiletest/src/runtest.rs` (`simulate-remapped-rust-src-base`).

Preserve the full paired study above. In a separate directory repeat
**all files**, under both compilers, with this link to the same checked
source root. Repeat the same 20 runtime controls as well. Change no
expected output and keep the same commands. Check the full library
source subtree digest across passes. Leave the compiler-source link
absent because the compiler source varies across builds. Record any
remaining failures, newly failing cases and changed failure text.
These are correlated configuration checks, never additional cases.
Both configurations are exploratory, including the additional pass
prompted by inspection of the reference.
The frozen manifest and commands still request 2,110 Rust files. The
first run of the third imports batch triggered a roster check. In
`src/tools/compiletest/src/lib.rs` the collector returns no tests below
a `compiletest-ignore-dir` marker. There is exactly one under these
directories. It covers six files in `imports/issue-26873-multifile`.
Check this marker against the source and expect **2,104 discovered
files**, before test revisions. Keep these six in the input manifest
and invocation. They are not driver-reported ignores.
## Two additional edition-specific cases

After the first complete Whole pass we inspected its 50 failures. A
second search for **any** line containing `run-fail` in all 2,110 files
found two conditional directives outside the 20-file pass. The first
scan matched only directives that were not qualified by revision. Our
earlier description of 20 as exhaustive was incorrect. Keep those 20,
the two compiler comparisons, both paths and the driver options
unchanged. Alongside them add a **separate** `--edition-controls` batch
for both compilers in both path conditions. Neither Joint nor these
two extra execution tests has run.

* `macros/unreachable-arg.rs` requests a failing program under edition
  2015 and a compile-time error under 2021.
* `macros/unreachable-format-args.rs` asks for a compile-time error
  under edition 2015 and a failing program under 2021.

Both sources contain only local variable bindings followed by an
unconditional `unreachable!` macro in `main`. Pin the source bytes,
run both revisions with `--run auto`, and report all four outcomes.
No compiled test programs outside the two explicit lists are executed.
The supplementary observation uses the same cases as the full pass.
