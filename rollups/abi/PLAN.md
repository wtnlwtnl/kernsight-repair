# The reversion and replacement of one member in #165760

This is follow-up to the [workload exercise](../mechanism/PLAN.md). On
2026-12-21, after reading the 53-panel provisional score, the explicit
revert search surfaced [#165856](https://github.com/rust-lang/rust/pull/165856).
It reverses [#165458](https://github.com/rust-lang/rust/pull/165458)
because of performance. The replacement
[#165881](https://github.com/rust-lang/rust/pull/165881) had a try comparison
on the revert commit and was later included in #166059. We have seen the
reported directions, the patch, the discussions and the original matches
(81/158 for this member). No deliberate rollback was made for the study.

* Retain the original 158 x86 instruction flags. Separate member #165458
  matches, other-only matches and unmatched flags. Check whether the
  reversion produced an opposing flag and a decline at all, on the same
  configurations. Show the later baseline drift. Do not infer an
  exact counterfactual by subtracting these effects.
* For other explicit post-merge rollback references, separate an action
  against a member from a performance-motivated action. Where a comparison
  is available inspect directions even for negative examples. The automatic
  reference check is deliberately narrow. Review direct links in addition
  to recording the pattern, with dispositions referenced to source.
* Obtain the CI builds for the bundled and isolated changes, their common
  parent, the parent of #165856, the revert, the try and the merged version
  of the replacement. Check the parent, isolated build and bundle for
  #166059 if available. Do not assume the try is the final code.
* Reuse the official tests at the replacement merge. Inspect Win32 object
  or assembly spellings for byte counts on 32-byte inputs. Inspect the
  LLVM-level checks separately because backend mangling can mask defects.
  Try the companion ThinLTO test against generated symbols. Use both i686
  Windows targets where supported, from the Linux host. Mark unsupported
  tests as such. This does not run or link applications on Windows.
* Check native Linux code generation with a tiny program, an independent
  library, and a generated set of exported functions. Use three fresh
  Cachegrind observations per condition per toolchain. Also inspect
  compiler query counts if supported. Compare the original change, the
  revert and the performance-oriented replacement to their own bases.
  Keep units and positive/negative outcomes explicit. No population inference.
