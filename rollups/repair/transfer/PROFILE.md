# Does the profile alone identify where the symbol change matters?

21 December 2026 UTC. Exploratory diagnostic after the archival study,
the output-mode experiments and local runs of Whole, R-111 and Both.
We have inspected their contrasts, the 31 tasks and their code-generation
options. All 20 keys matching A in that panel use debug or optimized
compilation. Every one dropped by at least 0.2% on replacing A. None of
the eight additional keys did, and one of the three unmatched keys did.
This split could simply reflect whether the compiler generates code.
Work on Joint and on the deletion builds is in progress. We have not
measured the single deletions on these selected workloads. We know the
full service results and have not computed the within-stratum comparisons
below. This check is a challenge to the interpretation of one case,
without confirmatory claims.

## Comparisons

For the original 158 alerts on #165760, compare two sets of keys a
maintainer might inspect for improvements at the actual reversal of A.

1. Every key with a debug or optimized profile.
2. Every key with a match to A on the common parent.

Keep the individual test on a single upward match separate from the
choice of A, which we already know the project reverted. Tabulate the
size of each set, how many in it had a downward service flag at reversal,
how many selected keys had no such flag and how many flagged decreases
lay outside the set. These are descriptive overlaps. Counts alone cannot
determine if a change was responsible, if an engineer would have chosen
A, or if the improvement was worth its cost.

For the 31-key panel repeat the tabulation using a local decrease of
at least 0.2% relative to W, separately for replacement of A, deletion
of A, and Joint. Only the deletion isolates the contribution of A to W.
The replacement can have a cost of its own and Joint has other changes.
Audit the binary or library outputs requested by the actual workloads.
Verify whether the simple profile distinction agrees with requesting
`link` in the leaf compiler's `--emit` list. A `link` request can be for
a Rust library, and does not imply a separate linker process. Use
medians and a sensitivity requiring separation by this margin on every
observed pair. Keep the reference, outcomes and thresholds separate
between service and local results.

## Looking within a common stratum

In each source separately, restrict to debug and optimized tasks.
Within each of the following partitions, count strata with both
A-matching and other configurations, the keys of each type, the
improvements in each set, and within-stratum pairs where only the
A match, only the other, both, or neither improved.

* Exact profile.
* Profile and scenario, including any incremental patch name.
* Profile and benchmark name.

Keep unmatched keys visible, and repeat after restricting to keys
matched by at least one member. A group with no overlap between the
two types of keys cannot inform this contrast. The pair counts reuse
configurations. No significance test, independent-pair interpretation
or adjustment for unobserved differences is appropriate.
