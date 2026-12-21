# Can a broad increase come with a measurable benefit?

21 December 2026 UTC. Exploratory follow-up on
[#165244](https://github.com/rust-lang/rust/pull/165244), selected
because it has the largest loss of coverage in the
[full-history comparison](../SEGMENTATION.md). Both the archive scores
and local repeats on the selected large-workspace key in this rollup
are available. The [weekly discussion](https://github.com/rust-lang/rustc-perf/blob/ee091931ffa5a28947ea277053ad1545aaadad9e/triage/2026/2026-11-02.md#L43-L69)
and [#164484](https://github.com/rust-lang/rust/pull/164484)
already report a reduction in Rust metadata. We know the statements
and the four reductions per profile in the PR description. No file
sizes for this experiment have been measured. This checks a reported
benefit with a fixed package graph rather than discovering it.

## Version and workload choices

* Use all seven unrolled members, the parent and the whole rollup
  from our archive. Verify the release and commit via `rustc -vV`,
  the same x86-64 platform and the same Cargo binary across versions.
  Use the compiler version controls of the
  [local repetition](../replication/DETERMINISM.md). Archive hashes and
  observations, excluding external crate sources and compiler binaries.
* Use the four crate names given in the description of #164484
  (tokio, tokio-util, serde_core and serde_json) plus the six
  pinned earlier [crate names and versions](../case/assets.py) used
  elsewhere in this study. Pin exact versions and dependency graph
  before collecting sizes. The PR did not specify the versions and
  features in this table. Do not expect to recover its exact numbers.
  Compile a single downstream library referring to all ten dependencies,
  with only the features needed for this exercise. Keep the graph and
  consumer fixed across every version.
* Use fresh target directories, Cargo check and Cargo build in release
  mode, with incremental compilation off. Require the dependent library
  to compile. Save byte counts for every direct dependency's `.rmeta`
  under each mode and compiler. Check the library names and that there is
  just one metadata file per direct dependency and mode. Do not run the
  compiled library. Keep missing compilers and failures explicit. A
  successful compilation exercises metadata reading. It is not a test
  of the correctness of a compiled program.

## Comparisons

Report signed fractional changes in file length from the parent
for every individual PR and W. Give per-mode medians and ranges
separately for the four cited names and the six other crates. Do
#164484 and the rollup both reduce every target? How many reductions,
ties and increases occur on #163359, the winner on the two persistent
keys? Does any other member exhibit a comparable reduction (at least
10% in the median within either group and mode)?

This is a file-size check, with one build per combination and no
inference about wall time or memory. It uses different workloads from
the two long-history cuts. There is no conversion from bytes to
instructions and no attempt to infer a maintenance utility function.
The published discussion supplies the trade-off. Our builds can
support or limit its applicability to other crates.
