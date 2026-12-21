# Testing an explanation for the smaller match in #165244

Exploratory plan, 21 December 2026 UTC. The archive, segmentation,
[metadata sizes](../metadata/README.md), the developer comments and
local results for a different, cheaper large-workspace task are known.
We have inspected compiler flags and the format of Rust's diagnostic
output. We have not compiled this workload for this comparison.

The [response to triage](https://github.com/rust-lang/rust/pull/163359#issuecomment-6607356865)
attributes most of the regression on serde_derive to different
codegen-unit (CGU) partitioning. Hence we select cell 477, the optimized
full build of serde_derive-1.0.219 on x86-64 Linux with one front-end
thread. The archived instruction count increases by about 4.15% on W
(#165244), 4.22% on B (#163359) and less than 0.1% on A (#164484).
Only B matches this key. It is one of the two changes located by both
full-history detectors in this rollup. The other, Cargo, is outside the
developer's specific explanation.

## Evidence on the partition

Use the same nine CI packages and Cargo version as for the byte check.
Use the [controlled](../replication/DETERMINISM.md) version setting
and the same workload archive as for the local repetitions. Hold the
root, options and source fixed across versions. Inspect the output
of `-Zprint-mono-items=yes` separately from any counter run. Require
success and preserve digests of the displayed items and CGU names.
See the [compiler source](https://github.com/rust-lang/rust/blob/c00686cd30dfffda3bc72295583573b85d4bc6f0/compiler/rustc_monomorphize/src/partitioning.rs).

Report counts of unique, duplicate, unassigned and multiply assigned
item names. Use items whose printed name is unique and maps to just
one unit on both sides of a comparison. Count how many unordered pairs
of these common items went from sharing a unit to being separated,
the reverse, and how many continued to share one. This is invariant
to relabeling entire units. Give the total number of possible pairs
and repeat with a common set of eligible items across versions.
A textual match alone cannot establish identical code.

Compare the parent P with A, B, W and the remaining five members
if the archives are still available. Also compare B with W. Repeat
the P versus B comparison with `-Ccodegen-units=1`. Expect different
grouping versus P on B and W under ordinary settings and no difference
with one unit on B. Keep contrary outcomes and failures explicit.

## Costs

On P and B run three fresh Cachegrind measurements per setting without
the print flag, first using the final compiler arguments captured
from Cargo as one condition and adding a one-unit override as the
other. Within version shuffle the six measured invocations with seed
163359. Keep dependencies, version overrides and edition unchanged.
Give all counts and compare B to P within mode by median ratio, then
give the difference of the two percentage changes in points. Report
extremes over observed ranges. If the archive direction reproduces,
does a single unit reduce that contrast? Also ask whether its absolute
magnitude is less than half that of the default contrast. A smaller
contrast without a positive default effect would be inconclusive.

Forcing one unit changes optimization opportunities and can change
implicit ThinLTO. This is a check of sensitivity to the setting.
It does not transplant a fixed partition, identify what fraction of
the effect is due to grouping alone or support shipping this option.
Parallelism, memory, program size and runtime may also change.
## Setup note

The lock includes both a registry copy of serde_derive 1.0.218 and the
benchmark crate 1.0.219. With the package name alone Cargo stopped at
selection before producing an invocation. The rerun selects the original
benchmark explicitly with `-p serde_derive@1.0.219`. No dependency, flag
or source revision was substituted. The scorer checks the package and
the effective compiler arguments.
