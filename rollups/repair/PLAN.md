# A small forward edit for path spans in Rust #165760

21 December 2026 UTC. This is an exploratory repair exercise. The
preliminary [factorial study](../factorial/PLAN.md) shows additional
instructions when parsing long paths with [#165047](https://github.com/rust-lang/rust/pull/165047)
(D). It also shows why dropping D can lose a useful macro diagnostic.
The original author anticipated a cost. We have inspected the old and
new code, aggregate measurements on the generated inputs, the assembly
of the span operation and the available benchmark names and file counts.
A small probe linked to the compiler's span library. Neither candidate
has been built or timed. No change will be sent upstream.

## What we intend to test

Keep the exact whole rollup, compiler flags, host, toolchain and other
23 PRs fixed. Compare four builds.

1. Whole. Build with all 24 PRs.
2. Removed. Undo just D in the compiler. This is a behavior-changing
   reference for cost.
3. Inline. Keep all functionality and mark the existing `Span::to`
   method `#[inline]`. This simple alternative can affect other callers.
4. Ordered. Keep the behavior of D. Specialize just its path accumulation
   call. An inline, parent-free pair of spans in root hygiene context
   with nondecreasing start and end positions has the first start and
   last end as its hull. If either operand fails the representation or
   order guard, or the result cannot be packed inline, use `Span::to`.
   Do not skip separators. Do not change the general method.

Do not select a winner on the generated example and stop. Record all
four builds including failures. Track source diffs, hashes, compiler
binary sizes and flags. These builds are separate from the 24-state
intervention menu. Do not add them to its solutions or to the historical
action count.

## Behavior before speed

* Link a differential driver to the actual candidate span library. Check
  returned spans for equality with `Span::to` over boundary lengths,
  reversed and overlapping intervals, and deterministic generated pairs.
  Include long intervals requiring interning. Compare complete span
  representations including context and parent. State which cases the
  driver can construct.
* Require the original macro path diagnostic to point to the correct
  file, line and columns. Compare compiler diagnostic output for a
  deterministic selection of upstream UI inputs containing `path`,
  `macro` or `span` in the relative filename or directory. Include the
  motivating case separately. Select the first 100 non-motivating files
  by SHA-256 of relative path, then filename. Record status, diagnostic
  digests and differences, including failures to compile. Use a fixed
  compiler invocation, with identical input directory and filenames across
  versions. Some UI files require extra flags, auxiliary crates or a
  different edition. Use them as differential probes and avoid counting
  an expected rejection or unsupported invocation as a passed UI test.
  Run compiler-only stages, without executing any test program.

## Measurement

* Use the six [source experiment](../factorial/README.md) workloads
  (including object emission) and the intermediate four-segment path.
  The original synthetic eight-segment path is a development example.
  The primary contrast is the median count with Ordered minus Whole
  divided by Whole for that path. Compare with the cost change on the
  one-segment path, the depth gradient, the two alternative builds and
  full compilation or documentation on the non-path inputs.
* For a separate transfer check, take each benchmark directory in
  [the pinned suite](../replication/runner.py) ending in a plain
  `-major.minor.patch` version, without further suffix. Choose one
  regular Rust source file in its `src/` subtree between 16 and 100 KiB
  inclusive by smallest SHA-256 of the benchmark-relative path, then
  filename. Keep all eligible benchmarks, record exclusions and use the
  unmodified bytes in the same parse-only mode as the path probes.
  These are real source files used outside their normal projects.
  Report file counts by direction and with separated run ranges,
  median and extrema, plus any files that fail. Do not equate parsed
  files with end-to-end crate builds or production speed.
* Use three independent compiler processes per input per build, one
  worker CPU per profile, a fixed shuffled workload order and Cachegrind
  instruction references as before. Treat a median reduction on a
  generated task as evidence only for that task. Inspect adverse changes
  on other inputs, especially those exceeding 0.2%. Report the maximum
  adverse change, including when the patch fails the check. No speed
  or correctness guarantee follows from this finite suite.
