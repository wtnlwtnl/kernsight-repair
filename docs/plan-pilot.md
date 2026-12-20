# Which timings can an index rollback share?

## Motivation and commitments before the new replay

The [stage pilot](stage-pilot.md) failed badly on both joined
query families. We know their outcomes, program text, detector
inputs and original plan-derived rankings. We have not built the
following equivalence classes or replayed a schedule derived from
them. These comparisons are exploratory. They cannot serve as an
independent replication of the choices motivating them.

A missing index on the inner table of a join may also change
queries nominally assigned to other edits. On each request, group
times for one query by the **physical plan for that query** in
each candidate schema. Compile plans without timing a query or
reading its output. Use the median within each group, rounded
as in the stage pilot. Use no estimate from a different request.
Keep the same guard, prospective action order, 20% threshold,
three-request nomination procedure, unpooled fresh measurements,
independent assessment and all original vetoes. Invalid pilot
outputs retain the original raw method for three candidates and
force abstention for more. Estimated requests carry zero weight
in confirmation and assessment.

### Input to the scheduler

For p candidates let V contain every singleton and pair. Include
the installed program 0 on every request. For each query take a
partition of {0} union V. In the SQL experiment plans are fixed
before the three pilot requests using SQLite EXPLAIN QUERY PLAN.
Use the same SQLite version as the experiment, databases, flags,
index definitions and queries. Compare the ordered tuples
returned by SQLite, including node IDs, parents and details.
No timings enter the partition. Use a regular key vector with
ticket 0. Check it against a second ordinary vector with ticket
1 and the original four edge bindings. Report discrepancies
rather than changing the representative. Share preparations by
schema. The number of preparations, schemas, and costs are
separate from the number of workload executions.

Plans are only a prediction of the scope for reusing a
measurement. Identical plan output need not imply identical
cost. Test for disagreement with the original one-stage model
before selection. For some query j, do any two versions with
the same bit j have different plans? For stages outside the
candidate set this requires a constant plan. This test has no
permission to inspect later measurements.

### Coverage problem

On **each** of three requests require at least min(d, |C|)
readings of every class C, counting 0 if present. Use d=3.
Thus a state that occurs in fewer than three versions must
be measured exhaustively. If all state costs on a request
are exact except for one arbitrary execution, the median
recovers each class of size at least three. A smaller class
does not have this guarantee even if we run every distinct
version on the request. A schedule cannot omit observations
from it under the stated requirement. d=1 is a separately
reported ablation with no protection against a timing error.

Minimize total executions while also physically exposing
every version at least once. Each row is a set without
duplicates. Write F for the family of feasible rows with 0
removed, including no requirement across requests. F is upward
closed. Let M contain its inclusion-minimal members and
f(X) be the minimum size of a feasible superset of X.

For the same partitions on all three requests the exact minimum is

$$
3 + \min_{A,B\in M}\left(
 |A|+|B|+ f(V\setminus (A\cup B))
\right).
$$

Indeed every solution can shrink its first two rows to
minimal subsets, transferring lost versions to the third row.
Adding a lost version there preserves its own feasibility and
costs at most what was saved. Conversely any two minimal rows
and a feasible extension of the uncovered versions suffice.
The proof also holds with a different family for each row and
f from the third row. Here use the common-partition case.
Compute f by taking minima over supersets, one bit at a time.
With n=|V| this last pass costs O(n 2^n), followed by at most
|M| squared lookups. We have n at most 15. Check against
independent exhaustive schedules on small partitions.

Break ties in the order of the binary masks of the first
two rows, then the third, with bits in candidate family order.
Include 0 in all three. At width three measure the entire
21-call pilot. At widths four and five use all 28 available
executions if feasible. To spend the remaining calls choose
an unmeasured (version, row) pair by fewest current appearances
of the version, then shortest row, then version index and row
index. Shuffle the order in an actual experiment. In this
replay use the archived relative order. No repair is proposed
from an infeasible width.

## Questions and controls

1. On the same direct and joined Chinook configurations (256
   each) and Sakila edits (960), retain the original
   three-candidate rankings and all denominators. Compare raw,
   own-stage pooling and plan-based pooling. Also try a fallback
   that uses raw if any plan depends on a different candidate
   bit and otherwise uses the original stage pilot. A second
   control groups by the set of named candidate indexes in the
   plan, ignoring all other details. A third uses a measured
   version's own reading when its class has fewer than three
   representatives, pooling the rest by full plan. Split results
   by the test for plan disagreement. This split is conditional
   on an eligible alarm.
2. For each maximum width (four and, for Chinook, five), choose
   the widest feasible prefix, falling back to the full three
   when necessary. Recompute once using d=1. Report feasibility
   and minimum cost before padding, number of pilot executions,
   actual width distribution and number of supported actions
   using a lower-ranked candidate. Do not let assessment choose
   which width to report. Compare the original three, fixed
   schedules from the first study and the adaptive schedules
   even where including more candidates costs successes.
3. Keep the supported complete rule count as the principal
   outcome. Count paired gains and losses, nominations,
   issued decisions without support, results at 500 bp and the
   same job-only alternative as in the stage pilot. Check all
   confirmations and assessments by independent enumeration.
   The comparison uses dense timing histories. A reduced schedule
   could change the physical timing distribution.
4. On eligible requests with omitted pilot versions, once all
   choices are frozen, compare their predicted and actual job
   durations on exactly the omitted cells. Compare the median
   absolute log ratio for full plan grouping, index-set grouping
   and own-stage grouping wherever the same schedule has
   enough information for each. Count separately when a method
   lacks a reading for a required state. This is a diagnostic
   of imputation on the pilot, never evidence of a successful
   rollback.

## First replay

We computed full plan output for 4,480 schema–query combinations
in SQLite 3.53.1. This covered 256 schema settings shared by
the two Chinook modes and 64 Sakila settings. Across 26,880
preparations including the five checks per combination, the
recorded plan never varied with the sampled parameter. Total
elapsed time including loading the databases, private index
construction and archiving was 3.96 s in this run (peak process
memory 421 MiB). The solver encountered 210 distinct constraint
systems. CPU cost of the offline replay includes decoding,
comparisons, alternative policies, assessment and enumeration.

### Does a plan predict a version?

There were 157, 170 and 861 eligible alarms for direct reports,
joined reports and Sakila respectively. At three candidates the
one-stage assumption disagreed with plan inspection for **0,
170 and 719** of them. All three estimates were available for
every omitted pilot version on the wider schedules. Entries are
median absolute natural log ratios on those exact same cells,
shown as plan grouping / own-stage grouping. Named indexes
alone yielded the same values to three decimals as full plans.
No estimates here enter confirmation.

|Widest prefix|Depth|Direct|Joined|Sakila|
|---|---:|---:|---:|---:|
|4|3|.057 / .057 (785)|none|.029 / .189 (4,305)|
|4|1|.066 / .066 (785)|.055 / .228 (850)|.032 / .216 (4,305)|
|5|3|.058 / .058 (3,140)|none|—|
|5|1|.059 / .059 (3,140)|.048 / .222 (3,400)|—|

At depth three the minimum pilot cost on direct queries was
23 executions for four candidates and 28 for five. For joined
reports it was **30–33** for four and **31–34** for five,
so every one of those settings required a reduction to three
before any screening execution. On Sakila the optimum ranged from
22 to 28 with four candidates, making all 861 eligible. At
depth one every requested width fit on every sample.
Depth three preserves three readings wherever possible within
the full menu. It cannot guarantee recovery on rare classes.

### Does that change the decision?

Each entry is the number of complete decisions with assessment
support followed by the number issued without that support.
All use the original denominator including missed opportunities.

|Grouping and width|Direct / 256|Joined / 256|Sakila / 960|
|---|---:|---:|---:|
|Original, 3|1 / 0|6 / 1|37 / 2|
|Own stage, 3|1 / 0|0 / 0|15 / 0|
|Full plan, 3|1 / 0|5 / 1|41 / 3|
|Full plan, up to 4, depth 3|2 / 0|5 / 1|42 / 3|
|Full plan, up to 4, depth 1|1 / 0|4 / 1|42 / 3|
|Full plan, up to 5, depth 3|2 / 0|5 / 1|—|

The index-set control reproduced the **same supported cases** as
the three-way full plans. Retaining own times for rare states
instead gave 1, 6 and 41 supported cases. Returning to raw on
any plan disagreement gave 1, 6 and 37. For the job-only target,
the raw, own-stage and plan counts were 78/83/83, 103/20/106 and
558/298/564 respectively. In the 719 nonlocal Sakila cases they
were 467/207/473. They were 91 under every grouping among the
other 142. A plan can fix a bad assumption without creating many
new opportunities over unpooled timings.

Against raw, up to four at depth three gained seven and lost two
on Sakila. The count supported at 500 bp rose from 31 to 36.
Scheduled calls across eligible releases increased from 24,529 to
31,024 and unsupported issues from two to three. No supported
local rule used the fourth-ranked edit. Direct reports gave one
supported rule using an additional edit and joined reports gave
none. These are different workloads, not independent replications
of one algorithmic effect.

## Further matched comparison specified after the first replay

We have seen those gains, losses and edit ranks. We have not
evaluated the following restriction. For each adaptive schedule
at both depths and maximum widths, keep **every physical pilot
call, timing estimate and rank position identical**. Remove
fourth and fifth candidates from the eligible action list only,
before nomination. Repeat the same confirmation and assessment
on the corresponding measured arms. Include job-only results
separately. Compare the original adaptive decisions with this
restriction, then compare the restricted decisions with the
three-candidate plan method. Charge the entire pilot even when
some measured versions can no longer be selected. This separates
choice of action from choice of observations. It does not
separate the effect of more calls from the effect of measuring
different versions.

### Holding observations fixed

Replaying all 1,472 settings with this restriction yielded
different explanations by workload. On Sakila, excluding the
fourth edit changed **no nomination** for either the job or
the complete rule, at either depth. The 42 complete supported
decisions remained 42. With only the three actions eligible,
changing the pilot observations at depth three gained two and
lost one versus the ordinary 21-call plan method (41). For
job-only it gained one and lost none. The other four of the
five net gains over the original 37 were already present at
three with plan grouping. No ability to select a fourth edit
is needed to explain these results.

On direct Chinook reports at depth three, the fourth or fifth
edit could matter. Allowing the extra choices turned one local
success into two, with one gain and no losses at either width
relative to the restriction. For the job-only target the gain
and loss counts were 2 and 0 at four, and 3 and 1 at five.
At five, changing the observations alone also lost two cases
against the three-way plan pilot, leaving the full five-way
procedure tied overall (83). No wider schedule at depth three
was feasible on the joined reports. At depth one the larger
choice set changed one joined local nomination with maximum
width five but neither procedure supported it.

These comparisons do not establish that larger menus
usually improve decisions. They separate the nominal
benefit of a larger action set from other effects of changing
the pilot design on exactly the recorded histories.

~~~sh
python -m pytest -q tests/test_plan_pilot.py tests/test_stage_pilot.py
python scripts/plan_shapes.py --out results/plan-pilot --verify
python scripts/plan_study.py --out results/plan-pilot --verify
python scripts/plan_choice_study.py --out results/plan-choices --verify
~~~

To rebuild SQLite plan output from source, include
--chinook /path/to/Chinook_Sqlite.sqlite and
--sakila /path/to/sakila_master.db with plan_shapes.py, using
the [Chinook](catalog.md) and [Sakila](access-paths.md) data
versions and the archived SQLite version. The other verifiers
need no database installation beyond the recorded outputs.
