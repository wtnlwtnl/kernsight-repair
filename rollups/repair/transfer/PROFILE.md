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
## Service comparison

[Key table](../../results/profile_keys.csv) ·
[Two selectors](../../results/profile_rule.csv) ·
[Stratified comparisons](../../results/profile_strata.csv) ·
[Scorer](../../src/profile_control.py)

On the 158 original flags, selecting the two code-generating profiles
would include all 77 flagged decreases at reversal, with 31 more
configurations. A match to A would select 76 of the 77 plus five more.
The missed change was cell 152, the optimized incremental patch on
diesel-2.2.10. The two selections are not nested. The 81 A matches
include one outside the two profiles, on the full check of tt-muncher.

| Among the 108 debug or optimized keys, hold fixed | Groups with both / all | Decreases on A matches | Decreases on other keys |
|---|---:|---:|---:|
| Profile | 2 / 2 | 76 / 80 | 1 / 28 |
| Profile and scenario | 8 / 17 | 57 / 60 | 1 / 24 |
| Profile and benchmark | 5 / 57 | 7 / 7 | 1 / 9 |

Only mixed groups contribute to the last two columns. Restricting
further to keys matched by some PR leaves just two mixed groups in the
last row, with two of two versus zero of six. The difference is visible
among some similar tasks but the strongest restriction has little
overlap. It cannot distinguish all explanations. A match has to come
from an actual individual measurement, whereas profile is free to read.

Use `python -S src/profile_control.py --service-only` for these records.
Without the switch, the program reads the separate local measurement
sets and writes to `repair/removals/results`. The field `matched` means
a match to A throughout, and `in_union` denotes any member match.
