# Can a third improvement buy freedom to keep one change?

## Design before workload calibration or new measurement

The [timing argument](balance.md) predicts that a two-deadline
crossing cannot survive five points of variation if effects add
exactly and both repairs together restore the previous time.
In the prior archive, 15 confirmed crossings did reach this width.
All 167 confirmation rows on which both singles met the job
requirements there had a faster pair than the pre-release reference.
We have also seen the [direct Chinook query results](catalog.md),
which rarely required even one switch, and other experiments on
these data. No new calibration, demands or timings have been
obtained yet for this study. Its purpose is to test the proposed
mechanism, not to estimate how frequently it occurs in the wild.

Use the same eight direct Chinook queries and the same pinned
database in private memory. Use all 28 unordered pairs of distinct
secondary indexes, each with both members initially present. Call
them A and B in schema order. Choose C and D as the next two
distinct other columns cyclically after B. Both are initially
unindexed. Leave all other indexes on. Installation removes A
and B and adds C. A proposed action may undo up to two of these
changes. One job has three stages. The first two are repeated
reports on A and B respectively. The third runs reports on C
followed by reports on D. A and B do not share a query. Requests
sample valid keys independently with replacement. Use the original
count and sum oracle before trusting any policy. Check the four
previous boundary parameters (null, −1, zero and beyond the maximum).
Do not include index migration, key generation or output checking
in the timer. This is a deliberate workload construction. All
reported times come from actual executions. Insert no waits.

## Conditions

Target a common pre-release time R of 8 ms in calibration and
an installed ratio I/R of 1.9. H is the designed fraction of
the reference saved by C. Delta is the intended excess of
each stage when A and B are missing, in units of R. Choose
six profiles per pair by crossing H in {0, 0.30} with a
skew z in {0, +0.25, −0.25}. Target excesses

    deltaA = (0.90 + H) / 2 + z
    deltaB = (0.90 + H) / 2 − z

and W/R = 1 − H after both repairs. In the zero-benefit profile
the C query count is zero. D still runs. In the balanced
profiles a single edit should leave 1.45R when H = 0 and
1.30R when H = 0.30. With skew the slower singleton should
leave 1.70R and 1.55R respectively. At five points the
two job limits are 0.75I and 1.45R. For a miss the easier
limits are 0.85I and 1.55R. Special timing ties matter.
Actual counts, input mix, caching and other noise may move
any setting away from these values.

Include a seventh, unchanged control per pair, with the
balanced H = 0.30 call counts. Such records have no deployment
and no opportunity for a repair. Enumerate all 196 settings.
Use public seed 614339 and a single shuffled schedule.
Use the same position assignment for each pair in the seven
profiles. Shuffle the three stage positions, with edits shuffled
correspondingly. No direction label is given to the detector,
ranker or pilot. Keep all settings including infeasible calibration.

### Calibration and rounding

For each query time one warm batch followed by 31 batches of
64 random keys with and without its index, pairing keys and
randomizing which runs first. Use the median per-call elapsed
costs of the measured batches. Use all indexes on except the one
omitted in the unindexed measurement. Divide the required
A and B excess and C saving by the corresponding positive
unindexed minus indexed cost, rounding to the nearest integer
with ties upward. Take at least one repetition of every active
query. Set D from the remaining pre-release time using its
unindexed cost, with the same rounding. For a nonpositive
difference or nonpositive remaining budget use one call and
flag the setting. Cap each query at 4,096 calls. Freeze counts
and save them before the experiment. Do not reject any setting or
revise counts based on subsequent alarms, timings or outcomes.
Report realized H, skew and installed ratio as measurement checks.
This setup assumes enough background work to exchange for the
added improvement. For costly indexed queries the remaining
budget might be negative. Compare all settings first.

## Monitoring and comparisons

* Use one pinned CPU, SQLite warm in-memory sessions and
  prepared statements. Record wall time using perf_counter_ns
  around each stage's execute/fetch loop. Collect thread_time_ns
  over the corresponding loop as a paired sensitivity check.
  Disable GC only around the timed execution. Archive both clocks,
  counts and order. Do not change method or clock after inspection.
* Use three warm jobs, 20 to 28 measured pre-release jobs
  (fixed across the seven profiles of each index pair), and
  twelve post-release jobs. Use the first 16 for the stage
  references. Use the original two-high combined detector
  (contract at 1), two-observation projection and 3-job pilot.
  Discard the first opportunity after an early alarm.
  On unchanged jobs count any alarm as early. Check the prefix
  independently. Count whether the top two recover A and B.
* For all non-controls record 3 pilot, 26 confirmation and
  32 held blocks of the current version and the six one- and
  two-change variants, even if no alarm would lead to such
  intervention. Randomize the order of all seven on each block.
  No reuse of a pilot or other decision ticket in assessment.
  Assessment may use the same key values. These are dense
  measured tables. Report physical counts and the cost charged
  to one method separately. Use no more than 80 pilot plus
  confirmation calls per method. These are iid-style comparisons.
  They do not receive the order guarantee of the paired design.
* Run the original boundary method, Fixed, Switch, subset and
  unrestricted enumeration on the same data. For the boundary
  method report all supported decisions, crossings and their
  endpoints. At 500 bp require the original range to cover the
  point, and the held panel to pass all harder hit and easier
  miss conditions there. The held majority is 17 of 32.
  For every supported crossing give the best single switch's
  unavoidable losses at nominal among all eight deadline sets.
  Keep the originally nominated pair.
* **Primary** outcome is the number of supported crossings
  extending through 500 bp for balanced H = 0.30 versus the
  same index pairs at balanced H = 0. Count paired gains and
  losses across the 28 pairs. Report both skew directions
  separately and all unissued cases. Secondary outcomes are
  support at zero and the exact endpoint, other procedures,
  measurement feasibility, recovery of A and B and number of
  monitoring and decision calls. Recompute everything under the
  thread clock as a diagnostic.
* For a second diagnostic ignore the alarm and nomination. On
  the first 13 confirmation blocks, require 10 votes on the
  intended two-edit policy. Choose A if only A is protected of
  the two, B if only B, AB if both. If neither is protected,
  choose A in schema order. Ignore C in this decision but
  enforce its deadline whenever requested. Test that same
  fixed mapping on all 32 assessment rows. Also count
  simultaneous job hits, the imbalance term and the algebraic
  residual. This is a mechanism check with known directions,
  unavailable to an actual repair procedure.

There are 28 index pairs sharing eight queries, **not** 196
independent faults. Workload changes can affect local difficulty
as well as total time. This is a stress test of two design
parameters, with no claim that a timing residual identifies
causal interactions or that indexed reports represent arbitrary
release changes.


## Observations

[All decisions](../results/balance-sql/audit.jsonl.gz) and
[paired counts](../results/balance-sql/study.json) retain all 196
settings. The primary wall-clock comparison gave **three gains
and zero losses**. Both single edits could support the job separately
while the combination of deadlines required the pair through five
points in settings 67, 81 and 146 (zero-based). The balanced
profile without C's benefit gave zero, with neither outcome in
the other 25 matched pairs. At nominal limits the paired result
was six gains and one loss. At the exact declared endpoints there
were five gains and one loss. The thread-clock check at five points
added setting 123, for four gains and zero losses. These clocks
measure the same queries on the same host.

|Target benefit|Skew|Timely / 28|Correct top two|Nominated|Fixed|Switch|Rule|Crossing|At 500|Matched job hits / 364|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|0|0|23|21|14|1|0|1|1|0|41|
|0|+.25|21|20|17|0|12|12|0|0|11|
|0|−.25|25|23|18|0|14|14|0|0|6|
|.30|0|23|23|17|0|0|6|6|3|201|
|.30|+.25|24|24|21|0|12|11|0|0|28|
|.30|−.25|22|22|17|0|12|11|0|0|19|

Above, supported counts refer to complete answers at zero.
“At 500” further requires a supported crossing at 500 bp.
The last column counts confirmation rows in which A and B both
hit the hard job requirements at 500 bp on the same request,
independent of any alarm. It uses 13 blocks for each of 28
settings. These rows are not independent incidents. Insisting on
the predetermined mapping with no alarm or selection gave the
same three gains and no losses at that width. The other profiles
produced no such gains. All seven supported nominal crossings
forced at least two wrong or unsupported single-switch answers
among the eight choices, even allowing the switch to see all votes.

**Controls and costs.** Nine of 28 unchanged jobs signaled. Thirty
changed jobs signaled early. The 138 timely alarms recovered both
dropped indexes in the first two ranks in 133 cases. Each method
used 5,196 monitor calls to stop or exhaust its prefix and 8,306
calls for nomination and confirmation. These totals use 21 pilot
calls even for a failed nomination. The actual dense archive also
contains unused measurements. It took 84,182 version invocations
excluding calibration, including 588 warm, 7,154 monitored, 4,704
edge, 3,528 pilot, 30,576 confirmation and 37,632 assessment calls.

**Comparison.** The rule supported 55 of 56 issued reports, against
one of one for Fixed and 50 of 50 for Switch. It gained 55 and lost
one to Fixed. It gained seven and lost two to Switch. Both enumerated
procedures returned the same supported cases. At 500 bp 31 of 35
had support, counting all shapes. At their exact endpoints 42 of
56 had support. Under the thread clock the corresponding numbers
are 57/58 at nominal, 32/37 at 500 and 44/58 at endpoints. Switch
supported 52/52. Two clocks are not two replications.

**What was manipulated?** In the balanced profiles the median
installed ratios were 1.929 and 1.965. Median W/R fell from
1.007 to 0.713. In the skewed profiles the measured signed skews
were close to the targets (within 0.009). Thirteen settings had
insufficient room for the desired D workload. Three were controls,
three balanced with benefit and seven right-skewed with benefit.
We kept all thirteen. None of the eight issued crossings had this
flag. C changes the allocated work as well as the speed of the
third stage. The profile comparison is therefore suggestive about
how spare time can help, without isolating the effect of one index.

**Post hoc explanation of two losses.** In settings 179 and 183
the original pilot allowed a second single edit to serve two choices
that Switch assigned to the pair. It hit on two of three requests
in each pilot, then on just three of 13 in each confirmation and
on eight and eleven of 32 in assessment respectively. Both full
anchor checks passed. The initial nomination overextended the
region of a single edit. Replacing it after confirmation would
reuse the same evidence and is not permitted.

~~~sh
python scripts/balance_sql_study.py --out results/balance-sql --verify
~~~

A fresh run uses the pinned unmodified Chinook database from the
[catalog trial](catalog.md), one logical CPU and a new output folder.
The read-only database on disk is copied into private in-memory
sessions.

~~~sh
taskset -c 0 python scripts/balance_sql_trial.py --data data/retail
python scripts/balance_sql_study.py
~~~
