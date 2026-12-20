# Does the timing environment change a decision?

## Rationale and fixed cohort

[The SQLite experiment](catalog.md) used sparse measurement in the live
trial, then a dense comparison and a 38-arm assessment. Of 195 retained
actions, 190 received positive majority evidence for the starting
requirement on 100 new requests, 179 for the entire claimed range and
seven of 14 for the five-point box. The independent shadow pilot with
plan attribution gave 181 decisions and all 181 received support for
their reported endpoints. Those trials used different requests. The
[proof about skipping cells](optimality.md) concerns a fixed score
matrix. It does not address possible changes in timings when additional
programs execute in the same session.

To test this assumption, freeze every retained live action and its
original reported range. Use all 195 episodes in a **new randomized
measurement**. We know the preceding summaries and the comparison by
workload and policy. We have not measured these new blocks. Do not change
the original summaries, retry another candidate or tune any parameters.
This follow-up concerns repeated measurement of previously selected
actions. Its population is these 195 decisions. It cannot measure
the overall effectiveness of an alternative controller.

## Three periods on the same inputs

Shuffle the episodes once. Each episode uses three consecutive periods
in a disposable one-thread SQLite replica, with the same fixed 256
in-memory databases as before. Use one core and the same library. No
refresh between periods. All periods use the same **128 new requests**
in the same order. Reset logical query inputs each time and check the
integer output for every observed arm using the independent dictionary
implementation. Keep the original per-stage references frozen.

* Two periods measure the minimum set of variants sufficient to record
  the complete contrast on every request. This means installed and
  selected for a singleton, or installed, selected and both singletons
  for a pair. No early stopping. This is a small matched block for
  assessment. It is not a new pilot or a replay of the exact live schedule.
* In the third, measure all 38 variants listed in the original assessment.
  For each request, choose a random permutation of the full panel.
  Restrict it to the smaller set for both small periods. Reuse the
  same relative order in all three.
* Assign the large period uniformly to one of the three positions
  independently per episode. Identify the small periods in time order.
  Use seed 99261437, independent substreams for order, input tokens and
  period assignment. Retain timings for the common arms, request and
  action order and any observed mismatch. All 38 arms run in the large
  period. No conclusions or selection based on unshared timings.

The primary endpoint for each period is support at the original
reported level. Require 65 or more votes for each relevant condition,
no loss of the nominee output, and the original pass of the independent
boundary probes. Report the difference between the number supported by
the full panel and the mean count for the two small panels. Count
disagreements between the two small periods as a measure of instability
without varying the number of variants. Also report support at the anchor
and for the 14 five-point claims, by workload, by preceding assessment
result and by period position. Compare job medians using matched ratios
for control and proposal. Distinguish positive evidence, majority
contradiction, an exact tie and an output loss. These are diagnostic
outcomes, without further hypothesis tests.

## A single test of a sharp null

Under a sharp null, the three period verdicts within each episode would
remain fixed for every assignment, allowing arbitrarily different period
effects but no effect of schedule on any period, including later
measurements. This assumption is stronger than equality in expectation.
For observed binary period results a, b, c and chosen large period j
let the integer contrast be three times the result at j minus the sum.
Its sum over episodes equals twice the primary difference. Enumerate
the exact null distribution by convolving the three equally likely
choices per episode using integer arithmetic. Report the probability
of an absolute contrast at least as large as observed. Use one two-sided
test at 0.05 on the fixed primary endpoint. No asymptotic independence
of similar workloads or independence of requests within a period
is required for the randomization calculation. Different choices of
the large period can affect later measurements, so a rejection need
not identify a specific mechanism such as CPU cache pressure.
Reproduction of the pseudorandom allocation is distinct from
replicating the timings.
