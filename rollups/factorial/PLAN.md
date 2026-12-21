# An executable subset test within Rust #165760

21 December 2026 UTC. This extension is exploratory and deliberately selected.
The archive results, two later actions, the available patches, the Windows
tests and some preliminary CI-compiler runs are known. We have downloaded
the source and initiated bootstrap for the bundled version. We have not
measured any source-built variant. This document fixes the comparison before
measuring those variants. It does not change the cohort or primary endpoint.

## Which edits and why

Four members in #165760 each match at least one otherwise unrepresented
flag. Together they match the entire observed union. The fifth matching
member (#163992) has one cell shared with #164217. Hold it and the other
19 members in place. Attempt the complete set of 16 combinations of
reversing the compiler and library changes of these four members.

* A = #165458, Windows symbol naming. Eight more builds will attempt to
  replace A by the subsequent upstream patch #165881, one in each context.
  Its first hunk has changed context (return type in declare.rs). Retain the
  old context and the entire upstream addition. Check the actual diff.
* B = #164217, tracking reads in derived implementations.
* C = #165569, introducing the experimental Move trait.
* D = #165047, handling path spans.

Use diffs of the specific unrolled commits against the original parent.
Limit edits to compiler/ and library/ so test expectations stay external.
A conflict in a UI test file for D does not affect these source changes.
Rebuild a stage-1 compiler and standard library from the bundle with the
tree's pinned bootstrap compiler and a common LLVM. Attempt rustdoc too.
Track the version, source hashes, tool and output hashes. Use the same
source and working paths. Group the cheaper backend changes within
contexts. Use a Gray code for the rest. Test the original bundle again
after edits to gauge rebuild drift. Avoid performance claims about build
duration. Log unsupported builds or failed checks.

Separately attempt local rebuilding on the exact pre-merge parent, with
zero and with each of A through D alone, for a matched reference. Inspect
the code differences including library source. Hold LLVM, compiler
settings, workload bytes, output mode and measurement tool constant.
A source-built stage-1 compiler differs from an official CI binary.

## Measurements

Use three fresh pinned Cachegrind runs per input per variant, saving
every count of user-mode instruction references and using the median.
Interleave inputs in a seeded order. Keep all results, including negative
ones. Temperature and frequency are not the outcome. Use single-threaded
compilation as in the earlier local exercises. Fix the Rust performance
suite snapshot bdea34a4519f5e23bdcd651966219c3281ac534a, the last commit
found before the recorded bundle revision's timestamp. The exact version
and wrapper executing at the service may differ.

1. Use the suite's dependency-free helloworld with debug and optimized
   code generation (A), unused-warnings metadata (B), and derive rustdoc
   JSON (C) if supported. These inputs were chosen from known hits for
   coverage of mechanisms and feasible local builds. Use direct compiler
   invocations. These are related to the service configurations but do not
   recreate service measurements or a production policy.
2. Reuse the one- and eight-segment parser inputs from the
   [workload plan](../mechanism/PLAN.md) for D. Protect the eight-segment
   cost. Keep the one-segment case as a specificity check. Compare the
   actual emitted constant bytes and the targeted Win32 spelling checks
   from the [ABI study](../abi/PLAN.md). Check also whether the compiler
   recognizes the Move feature and the changed dead-code diagnostic and
   whether a path diagnostic points to the intended text, where feasible.
3. For each suspected contributor, report the change on removal with all
   the others in place and the range across the eight possible backgrounds.
   Compare the replacement to A and to omitting A, including the spelling
   tests. Use an in-bundle change for each comparison. Differences below
   measured spread or rebuild drift should be treated with particular care.

## What would a constrained intervention require?

Count edits relative to the rollup. Replacing A counts once. Among the
tested variants, report all minimum-cardinality solutions under each
criterion, including no solution. Initially consider removal only.
The target is the corresponding local pre-merge parent plus 0.2% for
each protected input. Show 0.1, 0.5 and 1% as well. Compare each input
alone with their conjunction. If the parent cannot be built, use the
four-absent build as a clearly different reference. Consider the
spelling checks as an additional requirement, then allow replacement.
A successful check is limited to that witness. Removing a feature or a
diagnostic change remains a trade-off. This finite menu does not establish
the best fix across 24 members or a recommendation to land these changes.

Compare the measured outcomes with a linear projection starting from the
observed bundle and subtracting the corresponding single additions on
the parent. Compare also with a projection fitted to the four singleton
removals from the bundle. Evaluate the latter on held-out removals of at
least two changes only. Include a no-effect prediction. Summarize errors
and feasibility disagreements for the same protected inputs. Use paired
within-case contrasts. One event remains one event even with many builds.
