# Independent workload exercise on 24 members

This is an intentional case study, chosen from post-merge discussions after
we saw the sample described in EXTENSIONS.md. The [discussion of Rust
#165760](https://github.com/rust-lang/rust/pull/165760#issuecomment-6818235086)
describes a 27-hour investigation. It names four contributors to regressions
and another to improvements. At this point we have seen the number of
aggregate flags, the discussion, changed paths and the patches of these five
PRs. We have not scored this member panel. The case is not a random sample,
the workloads are new, and we know which changes we are targeting.

1. Reuse the official base, bundle, and all 24 single-member CI builds. Check
   the exact commit for every compiler and the fixed input hashes. Stage them
   one at a time. Run Cachegrind as for the linked functional case. Keep
   all observations, with three fresh processes per compiler and input.
2. [#165047](https://github.com/rust-lang/rust/pull/165047) changes the
   parser to chain spans along paths. Give the parser 4,096 references to one
   constant, with 1, 4 or 8 path segments. Use import aliases to hold the value
   fixed and pad the short spellings to equal source bytes. Use
   `-Zparse-crate-root-only` and separately compile and compare the emitted
   constant array across sources and compiler versions. Expect the change in
   instructions from one to eight segments to increase most for this PR.
   Compare the base, bundle and all members. Show the middle dose and the
   unadjusted values. This checks a mechanism in new inputs, not attribution
   of any particular upstream benchmark.
3. [#164217](https://github.com/rust-lang/rust/pull/164217) changes handling
   of an attribute used in derived implementations. Measure metadata builds
   of 32 small structures with and without derived Debug and Clone. Examine
   where this member ranks by the *difference* in the cost of deriving
   traits relative to base. Effects may be small, shared or absent. Report
   the contrast irrespective of its rank.
4. Include itoa 1.0.15 under the same metadata settings as in the first case
   to show what transfers to an unrelated library. Analyze these three
   contrasts separately. Rank by median per input before differencing,
   and report repeat ranges. No timing conversion, automatic patch,
   unique-cause claim or new sample for population inference.
