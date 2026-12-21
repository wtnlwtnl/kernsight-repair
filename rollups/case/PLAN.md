# A linked case, separate from the cohort

Added after inspecting the Rust discussions, before running these functional
checks or profiling any of these crate/version pairs. Exploratory. A basic
smoke check compiled one tiny independent function under Cachegrind.

Recall that [#162487](https://github.com/rust-lang/rust/pull/162487)
contains six PRs. The performance discussion links a single investigation,
a later [revert](https://github.com/rust-lang/rust/pull/162523) and an eventual
[reimplementation](https://github.com/rust-lang/rust/pull/163936). The issue
was selected deliberately because both a performance report and an action
exist. Selection on an outcome precludes prevalence or accuracy claims.
The full rollup changed hundreds of counters and the public record refers
to a lost compiler diagnostic. The direction on this case is already known.

* Obtain exact x86_64 GNU/Linux compilers and standard libraries from Rust
  CI for the pre-rollup parent, whole rollup and isolated #161423 build,
  plus the parent and merge of the revert and of the reimplementation.
  Check `rustc -vV` against the source commit. No global installation.
  Use only direct within-transition contrasts. The isolated build is a
  try build, so compare build metadata and report it separately.
* Check all four UI test sources touched by the reimplementation at its
  merge revision, including pass cases and the known FIXME. Keep the
  tests and compile flags fixed across all versions. Check annotated error
  **locations and diagnostic text**, including the body of
  `borrowck_env_fail`, not just process success. Report missing flags,
  changed diagnostics and unexpected errors. The negative witness uses
  experimental solver settings. Matching a diagnostic does not prove
  language correctness, especially where upstream tracks a known failure.
* Exercise unrelated compilation inputs with default solver settings.
  Compile itoa 1.0.15, ryu 1.0.20, arrayvec 0.7.6, smallvec 1.15.1,
  memchr 2.7.6 and unicode-ident 1.0.19 as library metadata with rustc
  directly (no Cargo build scripts, no optional feature flags). Retain
  failures. Record three separate fresh single-threaded process launches
  per available version and crate. Use Cachegrind instruction references
  on the same host. Report medians, paired directions, repeat spread and
  per-crate results. Compare with the direction of the Rust service data
  without pooling different counters. No wall-clock or production speedup
  claim. A measurement on the same host is not an independent site.
* The limited disk allows staging only a subset of compilers together.
  Fix shuffled input order within each toolchain. Count profiling
  instructions rather than using a wall-time race between successive
  toolchains. Log tool versions and checksums. Do not include upstream
  compiler binaries or test source in the repository.
* An after-the-fact archive cannot show what an alternative rollback would
  have done. The revert has its own parent. Compare same-cell directional
  reversals across the two transitions. Preserve any counterexamples.

A secondary, independently labelled illustration is the try build for
[#166248](https://github.com/rust-lang/rust/pull/166248#issuecomment-7039709285)
which was measured on top of #166230. Separate its exact-parent comparison
from later merge results. Its authors discuss a forward change. A try build
is neither a deployed repair nor a correctness certificate.
