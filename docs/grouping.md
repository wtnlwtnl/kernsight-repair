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

## What changed with eight consecutive inputs?

The 195 cases completed all 2,050,560 planned job executions. We
observed no output differences. The dedicated period supported
191 original reports. Interleaving 38 variants disagreed with it
on 16 cases. Grouping exactly the same work disagreed on seven.
In 11 cases grouping restored agreement and in two it broke it.
The reduction was **9 of 195, or 4.62 percentage points**.
Of the 8,192 equally likely assignments of the 13 discordant
cases under the sharp null, 184 are at least as extreme in absolute
value. This gives a two-sided p of 0.02246. Both losses were on
direct queries. Counts of improvements and losses were 5 and 2
on the 80 direct cases, 6 and 0 on the 115 with joins.

Cells give support / disagreement with the dedicated period for
the same outcome. Fourteen original claims reached five points.

|Period|Anchor (195)|Original report (195)|Five points (14)|Time ratio, current|Time ratio, action|
|---|---:|---:|---:|---:|---:|
|Dedicated|192 / 0|191 / 0|14 / 0|1.000|1.000|
|Small, interleaved|191 / 3|190 / 3|13 / 1|1.008|1.030|
|Small, grouped|192 / 2|191 / 2|14 / 0|1.008|1.042|
|38, interleaved|186 / 8|177 / 16|10 / 4|1.205|1.418|
|38, grouped|191 / 5|188 / 7|13 / 1|1.039|1.095|

Small and full panels disagreed on the original statement 15 times
when interleaving and five times with grouping. The 16 disagreements
with dedicated execution under full interleaving occurred 1, 5, 2,
3 and 5 times in period positions one to five. With grouping those
figures were 4, 1, 1, 0 and 1. The timing ratios are medians over
cases of ratios of within-period medians. Aggregates hide variation
and the dedicated measurement can itself be wrong for a deployment.
The result is about agreement with one specified reference in this
experiment. Testing a single group size does not identify an optimum.

An interruption split the randomized schedule after 74 completed
cases (901 seconds through the checkpoint). The trial replayed
completed records and repeated the incomplete case under the same
program, using 1,506 seconds in the final segment including final
replay validation. Source, environment and period identities are
checked on resume. The independent analysis took 23 seconds.

[Archive and verification data](../results/grouping/) ·
[Analysis](../scripts/grouping_study.py) ·
[Grouped stopping rule](../kernsight/grouped.py)

~~~bash
python scripts/grouping_study.py --out results/grouping --verify
# New measurement after obtaining Chinook per the catalog protocol
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 0 python scripts/grouping_trial.py --data data/retail
python scripts/grouping_study.py --decisions runs/grouping.csv
~~~
