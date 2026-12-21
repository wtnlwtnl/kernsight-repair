# All source subsets in a second, smaller rollup

Exploratory protocol dated 21 December 2026 UTC. We know the archive,
projections, the reviewed patches and partial local results for #165760
and the first events in the repetition exercise. We have fetched inputs
for this case. No local outcome on #162859 has been seen. It was chosen
because it is small (four PRs), all four modify compiler code, it has
a large gap (7 of 14), and there are increases and decreases. This is
deliberate selection on the outcome, not an independent test of prevalence.
It provides a chance to test all members in combination, including a
member with no match to an increase.

## Sources

Attempt to apply each of the four actual unrolled diffs in roster order
to the first parent of #162859. In this case include the rustdoc and test
changes too. Verify that the all-present state reproduces the actual
merged files. Track each source tree and toolchain by digest. Use the
pinned stage 0 and common LLVM from the merged build. Build stage 1 with
the same options as the first source experiment, without incremental
compiler builds. Reuse build artifacts. Use a Gray code and an endpoint
rebuild if feasible. Letters in this case are local to #162859.

| Bit (left to right) | PR | Purpose |
|---|---:|---|
| A | 162450 | Cache borrow checker block searches |
| B | 162543 | Keep intermediate reexports in the resolver |
| C | 162712 | Inline the first macro syntax-context mapping |
| D | 162747 | Simplify lowering of the abstract syntax tree |

The primary test universe is all 16 subsets. W = 1111 and P = 0000.
Check the behavior in Rust #81893 with the three upstream reexport test
files from #162543. Inspect the rendered documentation for a single item
linking to the structure and retaining all three documentation fragments.
A pass is a single functional witness. Keep the same input for all subsets.

## Measurement menu

Use rustc-perf abbaa50fbaeb412a570119cdf56ca7f4d3463382, the last default
branch commit returned by the API before W's version timestamp. Use each
key's profile, scenario, patch and benchmark. Capture the final Cargo
command, with a single front-end thread, incremental verification, both
version controls and a fresh incremental setup if applicable. Count the
leaf compiler's Cachegrind instructions as in the repetition study. Save
three fresh runs per version and key in seeded order and use medians.
Local linker settings, stage, dependencies and instrumentation can differ
from production. Use byte-identical workload inputs between versions.

1. Core. Group the 14 service increase keys by their vector of four member
   signs (up flag, down flag or neither). Take the cheapest key by parent
   count, then cell ID, per distinct vector. These are cells 14, 185, 295,
   347 and 525. This retains the opposed pair, an unmatched flag, and a
   match for each of the three members contributing to the union.
2. Trade-offs. For each PR take the cheapest single-thread configuration
   with a flagged decrease in both the whole and its isolated comparison.
   These are 436, 111, 646 and 157 respectively. The local data need not
   agree about the direction. Keep disagreements.
3. Extended. Attempt all nine additional increase keys (63, 70, 184, 345,
   352, 524, 529, 533, 583). Record failures. Prioritize completing the
   16-state core, then the complete improvement checks and extended panel.
   Report any changes to the planned menu explicitly.

## Decisions and baselines

Measure minimum removals from W under the same upward tolerances as for
#165760 (0.2% of P, also 0.1, 0.5 and 1%). A protected key passes if its
median does not exceed its own parent median times one plus tolerance.
Keep a separate sensitivity using the archived effective relevance cutoffs.
Use each flagged input alone, the core jointly, all flagged inputs if
available, and the service primary subset. Report all tied minimum subsets.
Then additionally protect the reexport test. Then also require the four
improvement inputs to cost no more than W plus the same relative tolerance.
Include zero-edit and impossible outcomes. Check conservative ranges by
comparing extremes of the three measurements. No inference about untested
behavior or recommending an upstream edit from one witness.

Compare measured minimum cardinality and feasibility to reverting all,
reverting a leading single member, and the two archive-style additive
anchors fitted to the local P, W and single additions. Assess point
prediction error on combinations not used in the fit, against no change
from W and the four observed single removals as a separate fit. For a
measured oracle, compare subset search with greedy restoration of removed
members and delta debugging of a sufficient removal set when the initial
set passes. Show ties, missing starting solutions and number of queries.
Do not treat measurement of a selected sample of the same 16 builds as
16 independent rollups. Source build and intervention data stay separate
from the original service endpoint.
