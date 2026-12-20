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
