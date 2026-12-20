# What if requests are not independent?

## Question and chronology

A trial triggered by a slowdown may see a burst of unusually repetitive
work. The next requests could involve a very different mix of operations.
Randomizing the order of candidate versions within a request does not
randomize the requests themselves. We ask whether a repair that appears
necessary in the first part of a fixed window remains necessary over
that window.

This is an extra analysis after the discovery results, theoretical
cost checks and preflight work. Measurements for the [second set of
mixed jobs](replication.md) and [SQLite](catalog.md) are in progress.
We have monitored completion logs, including the positions and total
episode times printed by the drivers. We have not looked at new
deployment results. Keep those trials, decisions and holdouts unchanged.
This is a new retrospective sampling experiment on their archived
tables. No additional incident, test or measured improvement is created
by reusing a block. Keep this analysis out of primary selection.

## Finite target and design

After a separate pilot fixes the action and a support path, consider
a fixed list of N future matched requests. Versions can differ across
requests in arbitrary ways but represent the same changes. Each has a
fixed potential score table. There is no independence or stationarity
condition on that table. The target at any level is **more than half
the requests in this list** supporting each of the required conditions.
It makes no claim about a request beyond the list. Complete measurement
would give the answer. When the measurement budget is smaller, draw n
distinct positions uniformly without replacement before collecting the
confirmation outcomes. Keep their time order. This is implementable with
a known window length and requires waiting through unselected positions.
A finite sample is only informative about a fixed potential table if
the omission of other observations does not affect the retained ones.

Choose the smallest k for which a hypergeometric variable with N items,
floor(N/2) successes and n draws has an upper tail at k of at most 0.05.
Apply the usual rule to the sample and enforce any output veto on it.
At the first unsupported level at least one fixed condition has at most
floor(N/2) successes in the population. Randomization gives this
condition at most the stated tail. This proves the bound on any
overstatement. The [monotonicity converse](optimality.md) substitutes
a finite column with exactly floor(N/2) high scores for the fair coin
and the worst-case sample tail for the binomial. No inference from a
deterministic prefix gives such a uniform assurance when at most half
the table is read. Even a perfect prefix can be followed by entirely
negative votes, giving a tie or worse. This argument excludes any
deterministic positive assertion from such a prefix over unrestricted
tables. It does not assert that a switch of regime always occurs.

## Comparison

Use two fixed families. First analyze homogeneous windows in recorded
order. Then concatenate two different workloads for the **same program
and release direction** to form a change of workload halfway through the
window. This is a deliberate stress test. Different experimental timing,
cache effects, trace baseline and workload each may contribute to a
difference. The time limit for each workload uses its own previous
reference. Consider each direction separately. A window never includes
another release's different edits.

* For the new mixed profiles use the same 336 primary deployments in each
  direction. Map the positions of all three historical edits explicitly
  when the order is permuted. Require identical installed and previous
  bindings per edit. Use the combined fixed alarm and three-request
  pilot on the starting profile with individual limits. Keep the
  remaining 27 chronological observations plus 20 assessment observations
  as a finite list of 47. When switching, append the corresponding 47
  from the other profile for a total of 94. The second profile is
  irrelevant to the trigger and nomination, including whether it would
  have alarmed.
* For SQLite use the 256 changed deployments in each direction with
  the same previous and current schemas. Use the fixed combined alarm,
  plan-based ranking and three-request **shadow** pilot on the starting
  workload with the overall limit. The list contains the first workload's
  100 assessment requests. In the switched case append the second
  workload's 100 for a total of 200. Do not change or recompute live
  installation. Apply the same four exceptional control checks on the
  nominee in each included workload. Count any veto separately.

Use n = 26 for single actions and n = 13 for pairs. Compare these
sampling rules for the same nomination and list.

1. Take the first n requests, use the original binomial cutoff and
   report the full supported target range. Do not call this a random
   sample from the list.
2. Draw a uniform subset and use the binomial cutoff on the same list.
3. Draw a uniform subset and use the finite cutoff above.

Compute each randomization distribution exactly. Count samples by
triples of binary failures at a threshold, preserving all coincidences
between columns. Suppress veto rows without changing the denominator.
At the first false threshold, the count of claims is the count of
overstatements at **any** reported level. Use grouped integer
combinations. Verify by exhaustive enumeration on small tables. Use
no fitted parameters and no random seed. The denominators include
all release assignments and separately all nominees. Include early
alarms and missing nominations as zero claims.

For each starting regime, the primary result is overstatement at any
level for the prefix versus the expected count under uniform finite
sampling in the switched case. Also report correct and incorrect
statements at the anchor and the five-percentage-point range. Indicate
the largest conditional probability of overstatement for the two
random policies. Show the homogeneous results without pooling. A sample
from a finite window overlaps the truth table. This is design-based
error assessment and cannot be presented as held-out validation. Report
the expected last selected position n(N+1)/(n+1) as the confirmation
horizon without early stopping. The number of executions is bounded by
the same ceiling as the pilot procedure. A cheap study can still take
longer in wall time when the target covers future workload changes.

## Two mixtures of the same routines

[Exact calculations and per-release evidence](../results/horizons/).
The first column is the initial workload. Each row starts from all
336 reversal comparisons. The starting trial nominated on 265
releases under original counts and 241 with one call.

|Window|Overstated by prefix|Expected, random binomial|Expected, random finite|Correct at five points, prefix / random finite|
|---|---:|---:|---:|---:|
|Original only|0|0.246|0.515|122 / 125.47|
|Original then one call|32|0.903|0.903|116 / 97.52|
|One call only|3|0.320|0.632|102 / 100.48|
|One call then original|5|0.868|0.868|100 / 99.66|

The gap was directional. After switching from original counts to
one call the prefix included unsupported levels in 32 of 265 nominated
windows. Eight even included an unsupported anchor. After the
reverse switch the prefix had five overstatements, none at the anchor.
The largest exact error probability on any switched window for either
randomized method was 3.50% after rounding. For 94 requests the two
random methods have identical cutoffs. The large change there comes
from sampling across the window. For 47, the finite cutoff for a
singleton is 17 of 26 in place of 18, increasing both coverage and risk.

The prefix made more correct five-point reports in the original-to-one
case. Uniform subsampling can also postpone a response. For 13 draws
from 94 the expected last request is 88.21 and for 26 it is 91.48
before early stopping. These are retrospective stress tests on
recombined observations, without a prospective service guarantee.

~~~bash
python scripts/window_study.py --source mixed --root results --verify
~~~

## Direct and joined queries

Use the matched schema assignments on 256 changed episodes per
direction. There were 126 nominations on direct jobs and 142 with
joins. Over the original 100 observations, the prefix overstated
at least one level on zero and one window respectively. The uniform
sampling expectations were 0.090 and 0.131. With the other workload
appended, direct followed by joined gave five overstatements and
the reverse gave 13. The corresponding expectations were 0.149 and
0.216 with a worst per-window probability of 2.842%. The binomial
and finite cutoffs coincided on these windows. Few targets had
evidence for a wide range across both workloads. The random designs
averaged 0.19 correctly declared five-point boxes in each direction.
See the [full counts](../results/horizons/catalog.json).

~~~bash
python scripts/window_study.py --source catalog --root results --verify
~~~
