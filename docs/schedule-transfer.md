# Does the same batching choice help on Sakila?

This follow-up was designed after [the Chinook experiment](grouping.md)
and the [original Sakila trial](access-paths.md). The earlier experiment
found fewer disagreements with a dedicated stream when grouping eight
consecutive requests by binding. On Sakila, 450 of 579 physical decisions
held at their reported endpoint under a 16-binding evaluation and 541
on the smaller one. Those two evaluations used **different** requests.
We have seen the gap and the earlier policy comparisons, but no new
measurement under the following protocol. Keep the original results.

## Fixed sample and execution schedule

Use all 579 retained actions from the 960 unshifted changes, regardless of
support, size or original level. Keep their references, selected action and
level frozen. Use seed 91750361. Shuffle cases and randomize all eight
period positions independently per case. No period affects a decision.
Use a new namespace of 64 uniform requests per case, identical between
periods, on the original six queries. Materialize request objects before
each period. Keep the same SQLite build, index states, connection pool
and Python reference semantics. Measure in a single process on one core.
Perform no cache flush. Save the identity of each timed input and version,
query durations of all bindings required to judge the recommendation
and any failed check. Verify the four edge queries outside the timer.
Only incomplete cases can be redone after interruption.

The **small** panel consists of the installed program, the proposal and
its nonempty proper subsets (two or four bindings). The **full** panel
has all 16. Each period uses the following order.

* Dedicated and replicate. Choose an independent uniform order of the
  small panel for each of these periods. Serve all 64 inputs per version
  before switching. The period labeled dedicated is always the primary
  comparison target. The replicate checks how much two such measurements
  can disagree. The names are assigned before randomizing period positions.
* Full, groups of 1, 2, 4 or 8. Draw a fresh random order of the full
  panel per block of eight requests and use the **same** order in all four
  periods. For each subgroup of b requests within a block, visit each
  binding and serve those b inputs consecutively. At b=1 this interleaves
  all 16 bindings per request. Every input sees the same order of variants
  in all four schedules. The amount of timed work is identical.
* Small, groups of 1 or 8. Restrict the same block permutations to the
  small panel and follow the same procedure. The order of common
  bindings is identical for each input across all six grouped periods.

## Decision and test

Assess each original claim on the new rows with 33 valid votes per
required condition, using [the fixed action levels](ranges.md), a veto
for an invalid recommendation and the original numerical reference.
The single primary endpoint is the supported status at the **original
reported level**. Level zero is the job criterion. Positive levels also
cover all stage choices with the same edit and the specified radius.
Require that the control remains valid. An invalid subset never proves
a miss. The reference schedule is a measurement, not ground truth.

Use the difference in the number of disagreements with dedicated
execution between **full 1 and full 8**. Positive means fewer with
eight. Compute the exact two-sided test of this contrast as in the
Chinook experiment. Conditional on all other assignments and the
unordered positions of full 1 and full 8, assignments are independent
fair flips by case. Under the sharp null that no outcome depends on
swapping those labels, including through carryover, the number favoring
eight among the discordant pairs follows a fair binomial. Use the
absolute difference and alpha 0.05. The reference replicate, sizes two
and four, small periods, measurement ratios, position effects, outcomes
by action size, initial job criterion and the 142 five-point claims are
descriptive. No tuning by those results. Keep all commissioned periods,
including unsupported outcomes. No inference over different projects.

This is a replication on a second sample database with the same engine.
Even if disagreement is reduced, batching may change relative durations,
and a dedicated run may be a poor representation of a concurrent service.

## Outcome

All 579 actions completed eight randomized periods on a single
CPU. All 2,690,560 job executions agreed with their respective
output oracles. We kept all of them. The full panel disagreed with
the dedicated run in **121 cases with one input per visit and 43
with eight**. The paired difference is 78/579, or 13.47 percentage
points. The direction matches the 16 versus seven result on Chinook.

- Grouping restored agreement in 90 cases and broke it in 12.
  Both agreed in 446 cases and both differed in 31. The conditional
  assignment test gives 2 times the sum of the binomial coefficients
  for 102 choose 0 through 102 choose 12, divided by 2 to the power
  102. This is 6.1254 times 10 to the power minus 16.
- The reference can change too. Two dedicated periods disagreed
  **42 times**. If we use the replicate as a target instead,
  interleaving disagreed 123 times and grouping 39 times.
  The primary comparison still uses the first label.
- In the 535 single-edit actions we gained 86 agreements and lost
  seven. In the 44 two-edit actions we gained four and lost five.
  No result here establishes that grouping helps judge a pair.
- All 142 actions reported at five points were single edits.
  Counting support at exactly five points, 44 survived interleaving
  versus 120 after grouping. In contrast, with only the original
  job goal both full periods supported 556 of the 579 retained
  actions. Agreement on that smaller question can obscure a large
  effect on deadline claims.

Cells under the outcomes give support / disagreement with the
dedicated target. Time ratios compare period medians with the
dedicated median for that case, then take the median across cases.

|Binding set, inputs per visit|Job (579)|Original report (579)|Five points (142)|Installed ratio|Selected ratio|
|---|---:|---:|---:|---:|---:|
|Dedicated|552 / 0|531 / 0|131 / 0|1.000|1.000|
|Replicate|554 / 26|533 / 42|130 / 15|1.000|0.999|
|Small, 1|558 / 22|524 / 47|120 / 23|1.005|1.050|
|Small, 8|560 / 20|536 / 37|125 / 14|1.003|1.025|
|Full, 1|556 / 26|436 / 121|44 / 87|1.065|1.223|
|Full, 2|559 / 19|456 / 99|74 / 61|1.042|1.155|
|Full, 4|556 / 24|501 / 58|107 / 28|1.023|1.085|
|Full, 8|556 / 20|518 / 43|120 / 21|1.013|1.051|

The 121 disagreements under full interleaving occurred 11, 18,
15, 13, 18, 13, 21 and 12 times at the eight positions. With eight
requests per visit the counts were 8, 7, 3, 9, 6, 4, 3 and 3.
Of the 143 reports that failed under interleaving, 137 lacked hits,
five lacked misses and one tied. With visits of eight these counts
were 47, 12 and two. These decompositions are descriptive.
The reference is a noisy execution context. Similar disagreement
counts do not establish equivalent schedules or an optimal visit size.

## Reproduction

The measurement and subsequent validation took 7,478 seconds
on one CPU with peak process RSS 241 MiB. The second analysis
took 23 seconds and checked the inverse deadline calculation against
integer comparisons on every decision. The archived identifiers
preserve order, durations of common variants and any mismatches.

~~~bash
python -m pytest tests/test_schedule.py
python scripts/schedule_study.py --out results/schedule --verify

# Optional new measurements after obtaining Sakila per docs/access-paths.md
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 0 python scripts/schedule_trial.py --data data/sakila
python scripts/schedule_study.py --decisions runs/schedule.csv
~~~
