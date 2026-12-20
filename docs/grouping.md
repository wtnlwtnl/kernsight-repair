# Can a large comparison better approximate a run of a single binding?

This follow-up uses all 195 selections from [Chinook](catalog.md),
including the failures in both assessments. We have seen the
[randomized follow-up](context.md). The 38-arm period supported 177
original claims compared with 189 in each restricted period. A large
comparison can displace the working set of a variant between calls.
Other mechanisms could give the same observation. We have not yet
collected any timings under the new ordering. We ask whether a change
of order at **constant work** brings the full assessment closer to
an explicitly specified reference. This is an informed, new experiment
on one sample database, not an independent discovery of the problem.

## Fixed procedure

Use the same queries, connection setup, checks, installation, chosen
action, original thresholds and reported level in every period.
Keep a single CPU. Draw 128 new ordinary requests per case, with
independent per-case tickets in a new namespace. Use seed 80437313.
Shuffle all 195 cases and randomize the five positions independently
for each case. Leave all period outcomes in the record. No exclusions
based on the reported levels. Never update the proposal.

* **Dedicated** processes the complete input stream at one binding
  before switching to another. Use only the common bindings, meaning
  the proposal, every strict subset and the installed program. Uniformly
  permute these two or four bindings once. This is a single-client,
  consecutive stream at each binding. Its result is the comparison
  target. It has its own noise and time drift. It is not a population
  truth or a measurement in a running service.
* In the other four periods use one of two panels (the 38 bindings
  of the original assessment, or only the common bindings) and one
  of two loop orders (interleaved or grouped). Partition the same
  requests into 16 consecutive groups of eight. Fix a fresh random
  order of the full set for each group, and keep that order in all
  four periods, restricted to the common bindings as necessary.
* **Interleaved** visits all bindings for an input before starting
  the next. **Grouped** serves the eight inputs consecutively at
  each binding before visiting the next binding. Both methods use
  exactly the same versions, requests and relative order of variants
  on every individual input. The interleaved comparator holds order
  fixed within a group, unlike the independently shuffled first
  crossover. Use eight as a power of two below the 13-request
  confirmation length, with 16 independent reorderings per period.
  No choice of group size using the new outcomes.
* Materialize the 128 input objects before each period to keep
  construction and verification independent of loop order. No dummy
  workload or deliberate flushing. Keep all common-arm timings,
  the ordering, exact request identities and all error verdicts.
  Compare every executed result with the Python reference. Reject
  the episode archive if a control is invalid or a planned call
  is missing. Persist complete episodes before moving to the next.
  On interruption use the original schedule and redo only an
  incomplete episode. Check the original boundary panel separately.

## Primary contrast

Score support for the **original reported level** by 65 valid votes
per condition with the candidate veto on every request. For each case
derive three binary outcomes D, I, G from the dedicated, 38-arm
interleaved and 38-arm grouped periods. The statistic is

    sum over cases of [ I differs from D ] − [ G differs from D ].

A positive result means grouping reduces disagreement. Use a
two-sided exact randomization test at 0.05. Conditional on all
other assignments and the unordered pair of full-panel positions
per case, either assignment is equally likely. Under the sharp null
that swapping the two full panel orders could not affect any verdict
(including carryover), only discordant pairs matter and the number
favoring grouping has a Binomial(discordant, 1/2) distribution.
This test concerns a comparison of schedules. Its independence comes
from randomized position selection, not from treating database
states or requests as independent systems. There is one primary
contrast. Report any period effects as diagnostics.

Also give descriptive results at the anchor and five points, by
workload and for the restricted panels. Check changes in agreement
between small and full at the same batching, and report medians of
the per-case job time ratios against dedicated measurement for
control and candidate. Track cases where grouping breaks agreement
as well as where it helps. A decision comparison alone cannot show
that all latencies match or that a chosen loop order works on other
databases. The 80-call trial budget does not include independent
experimental assessments of past proposals.

## Relation to the exact schedule

If a trial itself uses groups of up to b, decide what to execute
before each group. Freeze membership to that suggested by the
[score bounds](optimality.md) at its start. Reveal all rows before
updating the bounds. Under the same fixed score matrix this returns
the same answer. For a common horizon, any compulsory next cell is
still compulsory under group scheduling. In a model requiring the
same selected bindings for the whole group, each group is therefore
minimal for reproducing that answer. Each column can extend past
its last compulsory cell by at most b−1, as can the control.
A larger absolute measurement budget is never required than the
complete fixed schedule. These are statements about a fixed matrix.
Regrouping real jobs can change timings, as tested here. Separating
these two questions is essential.
