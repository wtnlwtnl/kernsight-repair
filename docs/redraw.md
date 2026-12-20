# How much can a short confirmation move a repair decision?

This is an **exploratory finite-table sensitivity analysis** after
the two randomized measurement experiments. We know the [native
image](physical.md) and [SQLite](schedule-transfer.md) decisions,
including gains, reversals, assessment support and headline timing
ratios. Their confirmatory questions and measurements are unchanged.
This protocol precedes counting the subsets below.

A maintainer may be able to afford 13 matched invocations for a
two-edit repair, or 26 for a singleton. If another such batch were
drawn from exactly the same workloads and measurements, would the
decision change? If two measurement schedules disagree on a whole
panel, will that difference still be apparent in a small batch?
The question concerns variation from **which recorded rows are
inspected**. Machine state and what would happen upon re-execution
are separate unknowns. This analysis gives no method permission
to rerun a test until it passes.

## What stays fixed

* On all 120 mixed native deployments, take the original alarm,
  pilot choice and the three proposed mappings (Rule, Fixed and
  Switch) of the selective-execution study. Count a nonreturn
  where selection failed. Use the 200 new photos, one recorded row
  per photo, common across methods, as the entire hypothetical
  population for that decision. Hold the four additional output
  checks fixed. No actual confirmation observation enters this
  population. Compare complete answers on all eight deadline choices
  at the nominal numbers. Also report the claim at five points.
* On Sakila use all 579 retained decisions of the unshifted study.
  Freeze the action and level actually reported. Take every
  64-request schedule in the eight-period follow-up separately.
  Use a common set of request IDs to compare schedules. Keep the
  job-only comparison separate. The reference for agreement is
  the period assigned to dedicated execution. Retain the second
  dedicated period. Main schedule comparison is 1 versus 8
  consecutive requests on the full 16-binding panel.
* Draw uniformly from **all** subsets of n distinct rows,
  n = 13 with k = 10 for a pair, n = 26 with k = 18 for a
  singleton. Do not change the cutoffs to improve power. This
  mimics the information available in a normal confirmation on
  a fixed post-pilot table. Do not require the results of the
  original confirmation to pass a second time as a prerequisite.
  There is no second alarm, pilot or selection.
* Count distinct vetoes and timing failures. At least k votes
  on every obligation are needed. Require all selected outputs of
  every recommended action to be valid in addition to the standing
  behavior checks. Invalid proper subsets cannot supply a miss.
  Do not remove an input just because an output is invalid. A
  complete panel uses a strict majority and the same output rule.
  Incomplete deployment records remain failures. This includes no
  assumptions about independence across columns or time.
* Give exact counts of passing subsets, and of those passing both
  procedures when compared on the same inputs. Also compare two
  **independent** subset draws with overlap allowed. Include pairs
  of draws of the same procedure on the same panel. Report expected
  counts by summing marginal probabilities over deployments. Keep
  decisions within a deployment paired on exactly the same rows
  unless explicitly drawing independent batches. There is no
  significance test over software projects.
* The secondary model draws rows uniformly **with** replacement.
  This is an exact iid sampling calculation for the empirical law
  only. It changes how often the same fixed request is selected,
  without adding information about noise in a new execution.

These analyses cannot subtract a universal 'noise term' from
a randomized treatment effect. They describe a different experiment
on each fully recorded set of measurements. In particular, an
unobserved veto elsewhere in a panel can be missed despite a valid
timing guarantee. Check the finite-population tail for a false
timing condition directly. Do not count unseen behavioral errors
as covered by that bound.

## Counting

For each necessary vote let F be the row IDs that cannot supply
it. Also store the union of all vetoed rows. On n selected IDs we
may include at most n − k members of each F and no veto. For counts
of passing **both** procedures, concatenate conditions and take the
union of vetoes. This retains within-request associations.

Remove vetoed IDs but keep them in the denominator. For the
remaining rows, a failure set contained in another set gives
a redundant constraint. Group rows with identical nonredundant
failure indicators. At each step keep the number of rows already
chosen and the failure count against each live condition. To choose
j of m rows in the new group multiply by C(m,j). With replacement,
if u rows have been drawn so far, multiply by C(u+j,j) times m to
the power j. This counts every interleaving of the new draws.
Discard excess failures. Forget the count on a condition after its
last possible failure. Induction on the groups counts every feasible
subset or ordered sample once. The total number of draws before
vetoes is C(N,n) or N to the power n. All raw counts are integers.
Only the summary converts the final rational values to decimals.
Run time can grow exponentially in the number of simultaneous
conditions.

For two probabilities a, b and common-draw intersection c,
disagreement has probability a + b − 2c. Independent draws instead
give a + b − 2ab. Neither is the probability of a change under a
new benchmark run. A false timing requirement on this table has at
most floor(N/2) votes. At N = 200 the exact hypergeometric upper
tails at the two cutoffs are 0.04090 (pair) and 0.02842 (single).
At N = 64 they are 0.02981 and 0.01057. We check the bound on every
claim with such a failing vote. It does not cover all unobserved
outputs. One bad row that otherwise leaves enough votes can escape
a 13-row sample from 200 with probability 187/200.

## Image results

Expected numbers out of the original 120 mixed releases. There
were 65 proposals. "Eligible" here and in the summary counts
these proposals, regardless of subsequent checks. "Panel" is
the count supported on the whole table with the post-pilot rule,
regardless of the original confirmation outcome. "Both" requires
a passing subset and panel support. "Two draws" counts expected
disagreements between two independent draws of the same procedure.

|Policy|Panel|Pass|Both|Two draws|Both at five points|
|---|---:|---:|---:|---:|---:|
|Rule|57|50.390|50.362|3.150|43.998|
|Fixed|38|34.789|34.736|1.457|32.461|
|Switch|53|47.155|47.127|2.758|40.876|

With replacement the three counts in Both become 50.299, 34.714
and 47.065. Rule and Fixed disagree in expectation on 15.65
common draws versus 17.06 independent ones summed over deployments.
For Rule and Switch the numbers are 3.23 and 5.99. There were six
proposed rules with pass probability strictly between 10% and 90%.
These are properties of frozen assessment values. The actual
confirmation used different photos, execution orders and periods.
Its 58 returns with 53 supported should not be confused with
sampled decisions from this same finite table.

## Scheduling results

On 579 frozen actions at their originally reported levels, the
expected number of disagreements with dedicated execution is
138.52 for a full panel visiting one request per version and
69.90 for a visit serving eight. Even the second dedicated
execution gives 61.25 expected disagreements. Independent draws
change the numbers to 138.67, 70.04 and 61.49. The full-table
figures are 121, 43 and 42. Agreement in this diagnostic includes
joint rejections. At the initial job criterion the three respective
common-draw results are 41.98, 37.08 and 41.46.

On the reported levels, holding the schedule and its timing values
fixed but drawing twice gives 12.71 disagreements for single
visits and 23.22 for visits of eight (15.19 dedicated). Even
though grouping reduced disagreement with the dedicated run,
it did not make the short-batch verdicts less sensitive to input
sampling on this table.

## Reproduction

The [compressed ledgers](../results/redraw) include denominators,
integer success and intersection counts and full-table conditions.
All counts can be reproduced offline without a timing script.

~~~sh
python scripts/redraw_study.py --source physical --out results/redraw --verify
python scripts/redraw_study.py --source schedule --out results/redraw --verify
python -m pytest tests/test_redraw.py
~~~
