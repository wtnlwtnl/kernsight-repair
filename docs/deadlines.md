# Which deadline makes a second edit necessary?

This study was designed after the three routine experiments, the first
SQLite study and the linked jobs. The [range analysis](ranges.md)
showed a frequent reversal. In the two repeat panels, dropping all
stage limits made one edit sufficient for 78 of 96 and 73 of 93
supported pairs. The original range approach can warn that one
fixed action lacks support beyond the anchor. It leaves open which
specific deadline requires a second edit and which other edit would
work without it. We have seen examples, including the first pandas
case in the manuscript. Treat all old panels as exploratory.

This additional comparison is fixed **before inspecting any results
of the Sakila or DuckDB trials**. Those trials are in progress.
Their counters, run times, preflight checks, reviewed schemas, issues
and query templates are known. Do not alter their protocols, sampling,
live decisions or outcomes. Here we will use their independent dense
comparisons at a new, stage-constrained majority goal. There is no
reselection on the fresh verdicts. This file is an internal design
record, without external registration.

## A complete answer for any subset of the deadlines

A job always needs to save strictly more than 20% against the control
and finish in at most 1.5 times its reference. Each stage may also
have a limit at 1.5 times its reference. Use a bit set J to denote
the protected stages. Keep every timing requirement fixed until
the later radius calculation. Keep the same invocation counts, output
checks and workload throughout.

Use the existing alarm and top-three ordering, and the existing
three-input screen for a stage-constrained action S. No alarm at
the right time or no proposal means no report. No pilot input may
enter confirmation. Among actions at or below S, a *rule* chooses
what to do for each J. A singleton S is constant. For a pair the
rule must specify exactly when the pair remains minimal, and give
a particular sufficient singleton in every other case. Only subsets
of S count. Do not claim the absence of an unrelated remedy.

1. The pilot already tests S at all stages. For each singleton of
   S, find every inclusion-maximal set of deadlines at which it
   gets at least two valid hits on the pilot. Require all three
   outputs of that singleton to be valid for it to be returned.
   Each successful input has a set of individually met deadlines.
   Use pairwise intersections on inputs that passed the job,
   discarding duplicates and sets properly contained in another.
   This gives at most six labeled sets from the two singletons.
2. Pool both lists and remove proper subsets, including those
   dominated by an entry from the other list. If two entries have
   identical sets keep the first singleton in the fixed ranking.
   Order remaining entries by singleton rank then numeric mask.
   Return the first label whose set contains J. If none covers J,
   return S. A literal special case has one entry containing all
   deadlines except one. That missing deadline alone makes the
   difference between the pair and the singleton.
3. Freeze this entire rule before opening fresh observations.
   The first question is still whether S is minimal at all stage
   deadlines. Then ask whether the rule is correct for **every**
   J. Then allow the same symmetric numerical variation as the
   range study for each applicable cap and the saving (basis-point
   resolution up to 20 percentage points). Always use the action
   the frozen rule assigns to J. A failed second question can
   leave a valid answer to the first. The constant comparator fixes
   S for all J, using the same inputs.

## What makes a complete answer correct?

For every J demand a valid hit by the returned action on a majority
of the population, and a valid miss on a majority for each of its
nonempty proper subsets, separately. An invalid result helps
neither side. Veto a branch used as a recommendation on any observed
output loss during confirmation or on a failed independent boundary
check. When a branch fails such a check it cannot count as a
successful complete answer. It cannot revoke an otherwise valid
claim made only for the all-deadline anchor using S. Do not use
an incompatible singleton as a fallback.

* Require S to hit at all deadlines. That suffices wherever it
  is used. Require every listed singleton to hit at its label's
  maximal set. That suffices for all masks covered by the label,
  even when several could cover J. No proper subset exists there.
* On every minimal J outside the union of the listed downsets,
  require a separate valid miss by each singleton. These tests
  suffice on all supersets assigned S. If there are no entries
  the only minimal uncovered J is empty.
* These conditions are also necessary. Each distinct maximal set
  is served only by its own label, and every minimal uncovered set
  is served by S. S is served at the complete set because the
  pilot would otherwise already have selected a singleton.
* At positive radius require hits at the hard corner and misses
  at the easy corner of the fixed-J box. Use the same smallest
  one-sided 5% binomial cutoff k of n confirmation inputs for
  every condition. The rule is a single conjunction. Any false
  conjunction has a fixed false member. Across levels, use the
  first false level as in the original test. This controls the
  chance that **any** certified assignment at any reported radius
  is false, conditional on the frozen pilot and iid future rows.
  It does not cover a subsequent choice between test procedures.
* For the main three-candidate design use 18 of 26 for a singleton
  and 10 of 13 for a pair. Even the full decision costs at most
  73 job executions counting matching controls and the pilot. Use
  the full array as a reference for the implementation. A complete
  policy can use both singletons and require all their outputs.
  The sparse costs of the one-action analysis do not transfer
  automatically.

## Contrasts and outcomes

For the primary contrast replay all **960 unshifted Sakila changes**,
with the aligned detector, plan attribution and top three. Use the
first 3 of 29 dense inputs, then the next 26 or 13. Use the 64
independent complete-cube assessment draws, no smaller-panel draws.
The strict empirical analogue requires 33 votes per condition.
Count complete reports, those with positive assessment support at
every assignment, the difference in supported reports from keeping
the same S everywhere, and paired wins/losses. Report all changed
episodes including early alarms, absences and abstentions. No claim
that a gain is guaranteed. Compare the two sham groups and 64 hot
episodes separately. Review nonconstant and single-deadline answers,
coverage at five points and the exact reported radius. Keep ties
distinct from majority contradictions. Also report the original
anchor count and retained pairs, as the opportunity for adaptation
depends on having multiple necessary edits in the first place.

Repeat as secondary contrasts on these sources.

* DuckDB's 56 changed jobs and 14 controls. Use its original alarm
  and ranker. Use the same three-input panel, 26 or 13 further inputs
  from the independent 61-draw comparison, and 65 of 128 held votes.
  These are **majority** claims. Do not compare them as if they
  supplied the primary 90% service target.
* All three GSO profiles under the two-reading rule and projected
  ranking. Keep the same pilot, sized confirmation rows and original
  20 assessment requests as the range analysis. Use 11 votes per
  condition. Report controls and three-reversal cases separately.
* Chinook as another exploratory study, 51 of 100 votes, using the
  original plan-plus-time ordered shortlist on the separate panel.
  Keep direct and joined queries separate. It may have few such
  pairs under stage constraints because eight indexes change.
* For linked jobs keep the original two-entry ranking, top-two
  pilot and 12 of 16 confirmation votes. Use 11 of 20 held votes.

Additional comparisons at the original numbers on the same
observations are (i) requiring alpha divided by the number of
possible deadline subsets, and (ii) using a single condition on
each binary decision endpoint, meaning a hit or miss checked
only at all gates and at none. For (ii), freeze the original
rule and **extrapolate** to the intermediate assignments solely
for measuring errors. This lacks a guarantee and will never be
used to issue a recommendation. Also ask whether each assessment
assignment has some minimal action among the selected family,
even if it differs from the pilot's choice. This hindsight reference
has no search or testing budget and cannot be deployed.

Reconstruct decisions with the held panels replaced or absent.
Compare every compressed certificate to explicit enumeration at
the operating point and the computed endpoints. Preserve all
differences, including losses against the simpler constant report.
Precision of the finite assessment remains distinct from the
population guarantee. Sampling many choices on one release does
not create independent software systems.

## Fast verification and exact cross-check

The pilot contributes at most three intersections per singleton. Let
C be their combined maximal sets. They store both the cases and their
assigned actions. For a proper singleton read one observation as the
mask of all local limits it meets at the *relaxed* corner if it meets
the job target. A valid job miss contributes nothing, even for the empty
set. An invalid output contributes the universal mask because it cannot
affirm a miss anywhere.

At a mask J assigned the pair, the required k misses in n observations
fail exactly when at least n−k+1 recorded masks contain J. This happens
somewhere outside the labeled sets exactly when some intersection
of n−k+1 recorded masks is itself outside them. In the forward direction,
such an intersection contains J, so no pilot set could contain it.
Conversely take the intersection itself as J. This argument also works
when J is empty. Thus we can check all the missing witnesses with
intersections of **four** observations in the 10-of-13 design, even
if there are hundreds of deadlines. For each singleton there are at
most 715 such tuples. Do this for each side separately.

The [implementation](../kernsight/deadlines.py) merges identical masks,
records the greatest multiplicity giving each intersection and discards
any covered intersection, since further intersections are subsets.
This is output-sensitive. The number of distinct intersections can
still grow exponentially in the smaller of the sample size and the
number of deadlines. A binary search in integer basis points needs
at most eleven additional checks after establishing the decision at
the original numbers.

The [reference](../scripts/deadline_reference.py) compares timings
with the exact rational values of recorded limits by cross-multiplication.
It sums the frequencies of containing sets for each possible mask,
traverses **every** assignment, checks each endpoint and checks failure
one basis point beyond whenever applicable. It also checks the constant
report against the earlier implementation. The online version needs no
held data. The [study](../scripts/deadline_study.py) passes those data
only after the decision has returned. All numbers below charge the
complete schedule, without speculative timing savings.

## Exploratory results

In each cell the first number counts complete rules, the second counts
those supported by all independent assessment conditions. “Constant”
fixes S. “Rule” uses the pilot boundary. “If needed” restricts that
column to nonconstant decisions. “One gate” is the subset of that
column for which just one deadline switches the action. The last two
columns adjust the cutoff for every mask, or omit testing the
intermediate masks, respectively. Only the latter lacks error control.

|Input|N|Constant|Rule|If needed|One gate|Adjusted|Endpoints only|
|---|---:|---:|---:|---:|---:|---:|---:|
|Discovery|336|116/115|159/156|43/41|38/36|125/124|179/164|
|Repeat|336|130/129|183/179|54/50|43/39|148/148|203/192|
|One call|336|106/104|155/152|49/48|48/47|121/119|170/163|
|Linked|288|20/19|20/19|0/0|0/0|18/17|20/19|
|Chinook|512|6/6|8/7|2/1|2/1|0/0|8/7|

* On the historical routines, the conditional rule gained 41, 50 and
  48 supported complete decisions, with no reverse discordance. Testing
  only endpoints produced 15, 11 and seven unsupported returns compared
  to three, four and three with full checks. The shortcut also found
  additional supported decisions. At a five-point numerical radius
  the full procedure issued 143/137, 165/161 and 137/134. The constant
  comparator issued 110/107, 124/123 and 100/97. None of the controls
  or the three-reversal stress cases received a complete answer.
* In discovery case 4 the maximal set for singleton A is {A,B}.
  Retain AC when C has its own time limit, and A otherwise. The common
  radius is 926 basis points, allowing savings from 10.74% to 29.26%
  and ceilings of 1.4074–1.5926 times baseline. All eight assignments
  received independent support across this entire range. The constant
  procedure only certified the all-deadline anchor.
* The linked jobs retained no pair at the all-deadline goal. There was
  no opportunity to simplify an action. On Chinook, with all eight
  deadlines required at the anchor, only 26 of 512 releases even gave
  a proposal. The direct and joined jobs yielded one and six supported
  rules respectively. This is a much narrower starting population than
  the job-only goal in the [original study](catalog.md).

[Per-episode records](../results/deadlines/)

~~~bash
python -m pytest tests/test_deadlines.py
python scripts/deadline_study.py --source discovery --out results/deadlines --verify
~~~

## DuckDB as an additional comparison

With all stages at the initial goal, 49 of 56 upgrades had timely
alerts and 18 produced a proposal. All seven anchor returns were
pairs and six received support. The complete rule and the constant
each gave two returns with two supported, and one at five points.
No nonconstant rule survived. The adjusted comparison gave one
supported return. Extrapolating endpoints gave three returns with
two supported. On the 14 unchanged controls there was a timely
alert on one, giving one sufficient and supported singleton.
The available SQL rewrite can speed up the existing release too.
This analysis uses a majority, separate from the [90% physical
trial](quantiles.md). The job and release remain the same across
both analyses.

~~~bash
python scripts/deadline_study.py --source duck --out results/deadlines --verify
~~~

## Previously specified primary comparison on Sakila

Of [960 primary transitions](access-paths.md), 861 triggered in time,
124 had a proposal and 41 passed at the all-deadline anchor, 39 of
them supported. Only six of those 39 were pairs. The complete answers
passed on 39 and had independent support on 37. Keeping the anchor
edit at every deadline choice passed on 35 and had support on 33.
All four gains were switches on a single deadline. No decision was
lost. This is **four more per 960**, or 0.42 percentage points, a small
gain in absolute terms. At five points the results were 32/31 versus
30/29. Through the exact endpoint 34 versus 32 survived. Endpoint
testing gave 41/38 and per-assignment correction gave 20/20.
Of 64 hot transitions only one produced a complete answer. It was
constant, supported at the nominal thresholds and five points.
Neither group of 64 shams returned an answer. We used 33 votes per
condition on the same independent 64-input panel of all 16 bindings.

The [decision records and statistics](../results/deadlines/paths.json)
have group names standard, hot, sham and sham_hot. This comparison was
specified before seeing decision results, after the schema, plans and
run counters were known. It uses six deadlines with the same query
templates in every trial. Replaying the full panel differs from making
a new measurement in a restricted context.
