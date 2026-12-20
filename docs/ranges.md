# Which targets justify the *same* rollback?

## Question and chronology

A maintainer might decide after a trial that 10% savings will do, that a
25% gain is required, or that an individual phase need not meet its own
limit. Those revisions can change **which** changes to undo. Testing one
specified target gives no general licence to search the measurements for
a more convenient one.

This analysis was designed after seeing the mixed, linked, native and
public-table results, including the difference between individual and
total budgets. The [replication](replication.md) is in progress. We have
seen its completion counter and elapsed costs only. Keep that experiment
unchanged. The target-range analysis below is an additional study,
specified before computing any replication summaries. It compares the
same nominations on identical observations. A label alone cannot improve
the number of actions at the original operating point.

## One action and a preordered sequence of questions

After the alarm and pilot, fix a single proposal S. A target is a predicate
on a matched execution with one control. Stricter means passing implies
passing the easier predicate on every block. At level zero use the requested
target. At each successive level enlarge the set of targets, always
keeping every earlier target. Each set has an easiest and hardest corner
in this partial order. All other targets must lie between them. The order,
directions, score resolution and sample size are frozen before any new
votes, conditional on the pilot. Targets are about the same distribution
of requests. Changing the workload is a different problem.

At each level require both of the following.

1. The nominated action matches the output and passes the **hardest**
   test with probability greater than one half.
2. Every nonempty proper subset returns a valid output and misses the
   **easiest** test with probability greater than one half, separately.

An invalid or missing subset result cannot establish that miss. A single
mismatch by S in the required checks vetoes retention. These marginal
majorities establish the minimality condition at **every** included target.
They need not come from the same majority of requests. A stronger
alternative requires a majority of matched requests witnessing all the
conditions simultaneously. This uses one conjunction per request.
The two methods are separate policies. Do not take the more favorable
answer on the same trigger. The reported object is an inner range, not
evidence that a repair fails immediately outside it.

### Why looking along this sequence is safe

For a fixed nominee, levels and experiment, a claim at any false level
must also pass the *first* false level because all vote sets shrink.
At that first false level at least one fixed coordinate has support at
most one half. The count for that coordinate has to reach the one-sided
binomial cutoff k in n fresh requests. This gives the same 0.05 upper
bound on overstating **any part of the reported range** as at one point.
No adjustment by the number of levels, corners or subsets is needed.
This is a fixed sequence of intersection-union tests, an application of
established multiple testing principles. The bound is per trigger.
It does not bound the error fraction among retained repairs, repeated
alarms, assessment disagreements or undetected functional losses.

The sampling condition is iid draws of matched blocks after selection.
Dependence between arms within a request is unrestricted. For the count
bound alone, it suffices that the same implicated coordinate at the first
false level has conditional probability at most one half at every draw
given the past. The usual binomial recurrence is monotone in the next
success probability. Arbitrary timing drift is outside the claim.
Request identities or a shuffled run order alone do not establish iid
sampling. A veto after testing can only reduce positive assertions.

For condition j and block i, let r(i,j) be the last passing level or −1.
The supported level is the minimum over j of the kth largest r(i,j)
over i. The matched alternative takes the kth largest of within-block
minima. These operations need not commute. For the marginal rule,
after each block compute lower and upper bounds on each kth statistic
by assigning the worst and best levels to unresolved entries. If u is
the minimum upper bound and a subset's lower bound is already at least
u, that subset can never determine a smaller result. Omit its future
executions. A negative u ends the trial. Collect every nominee output
until the horizon or rejection. Freeze any omission before each request.
Validate the result against all dense blocks and adversarial completions.
This observation schedule presumes unexecuted alternatives do not
affect timings of arms that remain. Filtered dense runs are a readout,
not a measurement of the runtime after omission.

[Optimality and extra cost](optimality.md) gives the converse under an
ordinal observation model, compulsory measurements in an online trial
and a tight price relative to checking only the starting target.

## Sequence used here

At level zero require strictly greater than 20% time reduction and no
more than 1.5 times the frozen reference. For the primary mixed comparison
use all three local limits too. Repeat separately starting with only the
job limit, and with that as primary on linked jobs. At level one allow
**any subset of individual limits**, keeping the overall bound. On
native Brotli start with the joint size constraint and let level one also
include removing it. In all cases a singleton has no proper subsets to test.

Now widen the box in steps of one basis point, up to 20 percentage points
on each side. At radius r (expressed as a fraction), vary the required
time reduction from 0.2 − r to 0.2 + r. Vary the total and each applicable
local ceiling independently between 1.5 − r and 1.5 + r times its own
reference. For the native case vary the applicable byte limit between
1.05 − r and 1.05 + r times installed bytes. A missing local or byte cap
is allowed. The hardest corner uses all caps at their tightest setting
and the largest saving. The easiest has only the most generous total cap
and the smallest saving. Intermediate targets, even those between grid
steps, are included within any confirmed box.

Use the first combined alarm, projected order, three-request pilot with
separate votes and the sized schedules of [the point policy](grades.md).
For the two additional mixed profiles use the same chronological rows
as [the replication](replication.md). Compare the original local and
job contracts, linked jobs and the dense native comparison separately.
Also compare a direct threshold nomination with its original longer
confirmation on mixed cases, and the calibrated CUSUM clock on all
three mixed datasets. Keep original boundary probes on linked and native.
A veto does not trigger an alternative. Keep early, absent and missed
opportunities in the denominators, and report controls separately.

Report counts for the anchor, optional limits, 1, 5, 10 and 20 percentage
points of variation. The primary new contrast is the difference between
the point decision and a **five percentage point** range, separating
singletons and pairs, in each of the two new profiles. On the 20
unseen blocks, check the same positive evidence predicate at 11 votes
and at 17 votes. Separate failure of S on a hard test from missing
evidence against a smaller set at the easy one. Inspect changes of
scope when the simpler contract is used. Do not interpret a 20-request
disagreement as a known type I error. Also report the disagreement at
the exact largest level returned and the costs of a complete and pruned
trial. Present the matched alternative separately.

Two conservative comparisons keep n fixed. Correct for 2,002 levels with
a Bonferroni threshold, and separately for the six reported levels.
The latter can only announce those six. A cutoff above n means a
claim cannot be issued. The nested procedure must reproduce ordinary
pointwise retention at level zero. Test that a deliberately substituted
held batch has no effect on the action, radius or number of executions.

## When the range need not contain a prespecified point

A separate method allows an arbitrary interval of relative savings at
fixed absolute and auxiliary caps. For each valid observation record the
largest integer basis-point margin passed by S, and the first margin
missed by each proper subset. Cap failures are misses even at zero.
Invalid outputs never support the relevant condition. For the upper
endpoint take the kth largest pass limit. For the lower endpoint take
the maximum across subsets of the kth smallest first miss. Intersect
with [0, 9,999] basis points. Use an empty result if the bounds cross.

Here an error could occur at either end. False restoration thresholds
form a suffix. The hardest-to-refute subset is the one with the longest
population prefix of false miss claims. An error on the low end must
pass this *one* subset's count at the last such threshold. The high
end similarly needs the nominee's count at the first false threshold.
Use two binomial tails for any compound set and one for singletons.
The result holds for any fixed finite grid. Retain the same n as the
main trial to isolate the price of asking both questions. Compare with
the invalid unadjusted two-sided exploration and a correction for
all conditions. Do not switch among these ranges after seeing them.

The factor two can be exact. Let equiprobable requests give gains (in
percent) of (25, 5, 0) or (35, 15, 0) for AB, A and B, with all outputs
valid and absolute constraints met. The pilot always chooses AB at 20%.
At 10%, a strict majority for A missing is false. At 30%, a strict
majority for AB passing is false. If k exceeds half the sample, the
two erroneous declarations are disjoint tails of the same fair count.
For k=10 of 13 the error for any freely reported threshold is 9.23%.
The anchored rule cannot report either extreme without supporting both.
Check the construction by enumeration and compute exact coverage on the
finite populations where independent workload draws can be modeled.

The guarantees attach to a **single chosen protocol** and a fixed
proposal. They do not correct selection between protocols, pilot
strategies or publication of a selected subgroup.

### Interpreting an absent range

After calculating the first discovery summary (but before computing any
replication summaries), we added an explicit check for changes supported by
the held blocks. Restrict to proposals supported at the original point on
11 of 20 per coordinate. Among these, classify separately a valid strict
subset attaining the easier endpoint on at least 11 of 20, the nominee
missing the harder endpoint on at least 11 of 20, and ties. Require the
usual boundary check on an alternative called feasible. The range
itself concerns observable matched votes. Independent boundary checks
veto the nominee, and an additional flag marks an incompatible subset.
Do not credit an invalid output as a timing miss.

### Timing replays

[Decision tables](../results/ranges/). The first mixed release study is
exploratory. Columns show range statements and the number supported at
the corresponding point by new requests. At the five-point range the
job limit can vary from 1.45 to 1.55 times reference, and savings from
15% to 25%. The alternative columns use the same observations with a
separate allocation per reported level or per grid step, respectively.
Controls received no range statement.

|Pilot and fixed clock|Anchor|Auxiliary optional|Five points|Six-way / grid, five points|Complete / required calls|
|---|---:|---:|---:|---:|---:|
|Mixed, individual (336)|190 / 187|116 / 115|110 / 107|99 / 61|18,214 / 16,715|
|Mixed, overall (336)|235 / 234|126 / 123|120 / 115|105 / 62|19,254 / 18,603|
|Linked, overall (288)|45 / 42|17 / 15|15 / 14|11 / 3|6,992 / 6,205|
|Brotli, joint (360)|12 / 12|11 / 11|2 / 2|1 / 0|5,188 / 4,591|

For the 85 two-member mixed claims with individual limits, 83 had fresh
evidence at the original point. Of these 83, a singleton satisfied the
job-only target in 66, one had a tie and 16 still had fresh evidence
across both specifications. The procedure supported this change of
specification on 11 pairs, all supported on assessment. In the opposite
direction, of 214 singleton claims under the job specification, 213 had
fresh evidence. In 91 of these 213 the same action missed the individual
target on a majority, and two tied. The range report covered two of the
91 incorrectly relative to the new blocks. Evidence at the original point
can therefore coexist with a wide change in what is sufficient.

Checking the *exact returned endpoint* is stricter than checking one
named point. Of the initial 190 individual-limit claims, 175 reached their
returned endpoint again. The corresponding counts were 219/235, 41/45 and
9/12 on the next three rows. This comparison covers random endpoints
against a second finite sample. It is not a population coverage estimate.

### Additional external calculation

For the [ICSE 2023 measurements](workloads.md), use every original
orientation of dimension two and three. The absolute cap and relative
saving vary together as above. No auxiliary limit applies. Condition
on one complete table as a finite population, drawing workloads
independently and uniformly with replacement. Keep all within-request
dependencies. Use the existing three-request pilot and horizon. Evaluate
reported versus true endpoint probabilities including selection, and
check both adjusted and unadjusted free ranges. Compare with measured
cells only. This is an evaluation of a sampling model, not a proposed
way to query an already known table. With access to the entire table
one can read the truth directly.

For each ordered list of thresholds, on any fixed realization the
accepted thresholds form a consecutive subsequence. This also holds if
one first removes all population-supported thresholds from the list.
Thus the number of realizations accepting *any* unsupported threshold
is the sum of the counts accepting each one, minus the sum accepting
each consecutive pair of unsupported thresholds. A run of length a
contributes a − (a − 1) = 1. Use only the breakpoints at which a vote
changes. Obtain the count at two thresholds using the harder pass and
easier miss comparisons. Each count uses [the exact intersection
calculation](family.md). For the anchored range only the first false
level is needed. Check the arithmetic by independent enumeration on
small populations. This calculation was designed after seeing the
initial experimental table above.

[Exact results and anomalous cells](../results/workloads/ranges.json).
In 127,884 orientations with two or three switches (4,158 with an available
singleton or pair at 20%), the largest model probability of overstating
any part of an anchored range was 3.841%. This integrates over pilot
selection. Conditional on a particular nominee the largest probability
was 4.615%. The free-interval rule with two tails for pairs had maximum
unconditional probability 3.841% as well.

Reusing the one-point cutoff for the entire free interval exceeded
5% on four jump3r settings and three Z3 settings. Its worst probability
was 7.663% on jump3r, falling to 2.127% on the very same orientation
after accounting for the two endpoints. That example includes repeated
option vectors. The three Z3 examples have unique vectors. The maximum
over the tested orientations is a stress statistic. It is neither an
average error rate nor a bound for data beyond this sampling model.

~~~bash
python scripts/range_external.py --out results/workloads --verify
python scripts/range_study.py --source discovery --root results --verify
pytest tests/test_ranges.py tests/test_range_exact.py
~~~

### Replication and cost

Following the [two new workload profiles](replication.md), the same
comparison gave the results below. At each level a cell counts reports
and those with strict support in the 20-request assessment. All rows
have 336 releases. No control received a range report under the pilot.

|Profile|Anchor|Optional limits|Five points|Ten points|Twenty points|Exact endpoint supported|
|---|---:|---:|---:|---:|---:|---:|
|Repeat, stages|212 / 210|130 / 129|124 / 123|115 / 115|96 / 95|204 / 212|
|One call, stages|186 / 184|106 / 104|100 / 97|93 / 88|71 / 67|175 / 186|
|Repeat, job|262 / 258|136 / 136|129 / 128|120 / 120|98 / 97|253 / 262|
|One call, job|216 / 213|110 / 107|102 / 99|95 / 90|72 / 68|200 / 216|

* Of 98 two-edit reports with stage limits on the repeated profile,
  96 received strict independent support. In 78 of the 96, removing
  the stage limits made a singleton feasible. The range rule covered
  this change of contract for 16 pairs, 15 supported on assessment.
  With one call these four numbers were 93 of 93, 73, and 13 of 13.
* Starting at the job target produced 230 supported singletons out
  of 233 and 194 of 197. Respectively 104 and 94 of these supported
  actions missed the individual-stage goal on a majority. A further
  two and four had ties. This is a change of requirement with a fixed
  action. The separate comparison of which actions a fresh invocation
  would propose appears in the replication reports.
* Among the stage-limit pairs, at five points the rule issued 14
  reports with 14 supported on the repeated profile and nine with
  eight supported at one call. The corresponding job-only singletons
  gave 113 with 112 and 93 with 91. The additional losses from the
  optional step to five points were smaller than the loss of reports
  on making the stage criterion optional.

The [cost proof](optimality.md) was established after the discovery
readout. The same cell-necessity test applied to every fresh profile.
All totals include pilot executions. The comparator in the last column
can see the array before choosing its evidence and cannot be implemented
as an online policy.

|Pilot and fixed clock|Dense|Anchor only|Range|Releases paying extra|Hindsight certificate|
|---|---:|---:|---:|---:|---:|
|Initial, stages|18,214|16,701|16,715|5|15,718|
|Repeat, stages|19,912|18,335|18,358|9|17,204|
|One call, stages|18,538|16,892|16,910|7|15,815|
|Initial, job|19,254|18,598|18,603|3|18,242|
|Repeat, job|20,692|20,234|20,242|5|19,865|
|One call, job|19,578|18,544|18,551|4|17,789|
|Linked|6,992|6,194|6,205|4|5,764|
|Brotli|5,188|4,588|4,591|2|4,108|
